# SPDX-License-Identifier: AGPL-3.0-only

"""JSON answers of a model: find the JSON in the answer text and check it against a JSON schema.

Internal to the ``llm`` module (other modules use :meth:`halewise.modules.llm.ports.LLM.complete_json`).

The validator covers the JSON-schema subset that hand-written schemas and pydantic's ``model_json_schema()`` use:
``type`` (also a list such as ``["number", "null"]``), ``properties``, ``required``, ``additionalProperties``,
``items``, ``prefixItems``, ``enum``, ``const``, ``minimum``/``maximum`` (also exclusive), ``minLength``/
``maxLength``, ``minItems``/``maxItems``, ``anyOf``/``oneOf``/``allOf`` and local ``$ref`` (``#/$defs/…``).
Other keywords (``format``, ``pattern``, ``description`` …) are ignored.
"""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any, Final

MAX_ERRORS: Final = 5
"""Errors reported per answer (enough to let the model correct itself)."""

_FENCE: Final = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def json_instruction(schema: Mapping[str, Any]) -> str:
    """Return the system-prompt addition that asks for one JSON object matching ``schema``."""
    return (
        "Answer with exactly one JSON object that matches this JSON schema. Write nothing else: no explanation, "
        "no Markdown, no code fence.\n<json-schema>\n"
        + json.dumps(schema, ensure_ascii=False)
        + "\n</json-schema>"
    )


def extract_json(text: str) -> Any:
    """Return the JSON value in a model answer.

    Tries, in order: the whole text, the content of a Markdown code fence, the first balanced ``{…}`` or ``[…]``.

    Raises:
        ValueError: If the text contains no JSON value.
    """
    candidates = [text.strip(), *(match.strip() for match in _FENCE.findall(text))]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char not in "{[":
            continue
        try:
            value, _ = decoder.raw_decode(text, index)
        except json.JSONDecodeError:
            continue
        return value
    raise ValueError("no JSON in the answer")


def validate(value: Any, schema: Mapping[str, Any]) -> list[str]:
    """Check ``value`` against ``schema``.

    Returns:
        Up to :data:`MAX_ERRORS` error messages (``"$.items[0].kcal: expected number"``); empty if valid.
    """
    errors: list[str] = []
    _check(value, schema, schema, "$", errors)
    return errors[:MAX_ERRORS]


_TYPES: Final[dict[str, tuple[type, ...]]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "boolean": (bool,),
    "null": (type(None),),
}


def _is_type(value: Any, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    return isinstance(value, _TYPES.get(name, (object,)))


def _resolve(ref: str, root: Mapping[str, Any]) -> Mapping[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"only local $ref is supported: {ref}")
    node: Any = root
    for part in ref[2:].split("/"):
        node = node[part.replace("~1", "/").replace("~0", "~")]
    if not isinstance(node, Mapping):
        raise ValueError(f"$ref does not point to a schema: {ref}")
    return node


def _check(
    value: Any, schema: Mapping[str, Any] | bool, root: Mapping[str, Any], path: str, errors: list[str]
) -> None:
    if schema is True:
        return
    if schema is False:
        errors.append(f"{path}: not allowed")
        return
    if "$ref" in schema:
        _check(value, _resolve(str(schema["$ref"]), root), root, path, errors)
    expected = schema.get("type")
    if expected is not None:
        names = [expected] if isinstance(expected, str) else list(expected)
        if not any(_is_type(value, name) for name in names):
            errors.append(f"{path}: expected {' or '.join(names)}")
            return
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: must be one of {json.dumps(schema['enum'], ensure_ascii=False)}")
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: must be {json.dumps(schema['const'], ensure_ascii=False)}")
    for keyword in ("anyOf", "oneOf"):
        if keyword in schema:
            matches = sum(not _errors_of(value, option, root) for option in schema[keyword])
            if matches == 0 or (keyword == "oneOf" and matches > 1):
                errors.append(f"{path}: matches {matches} of the {keyword} options")
    for option in schema.get("allOf", ()):
        _check(value, option, root, path, errors)
    if isinstance(value, dict):
        _check_object(value, schema, root, path, errors)
    elif isinstance(value, list):
        _check_array(value, schema, root, path, errors)
    elif isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']} characters")
    elif _is_type(value, "number"):
        _check_number(value, schema, path, errors)


def _errors_of(value: Any, schema: Mapping[str, Any] | bool, root: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    _check(value, schema, root, "$", errors)
    return errors


def _check_object(
    value: dict[str, Any], schema: Mapping[str, Any], root: Mapping[str, Any], path: str, errors: list[str]
) -> None:
    properties: Mapping[str, Any] = schema.get("properties", {})
    errors.extend(f"{path}.{key}: missing" for key in schema.get("required", ()) if key not in value)
    extra = schema.get("additionalProperties", True)
    for key, item in value.items():
        if key in properties:
            _check(item, properties[key], root, f"{path}.{key}", errors)
        elif extra is False:
            errors.append(f"{path}.{key}: unknown property")
        elif isinstance(extra, Mapping):
            _check(item, extra, root, f"{path}.{key}", errors)


def _check_array(
    value: list[Any], schema: Mapping[str, Any], root: Mapping[str, Any], path: str, errors: list[str]
) -> None:
    if "minItems" in schema and len(value) < schema["minItems"]:
        errors.append(f"{path}: fewer than {schema['minItems']} items")
    if "maxItems" in schema and len(value) > schema["maxItems"]:
        errors.append(f"{path}: more than {schema['maxItems']} items")
    prefix: Sequence[Any] = schema.get("prefixItems", ())
    items = schema.get("items")
    for index, item in enumerate(value):
        if index < len(prefix):
            _check(item, prefix[index], root, f"{path}[{index}]", errors)
        elif items is not None:
            _check(item, items, root, f"{path}[{index}]", errors)


def _check_number(value: float, schema: Mapping[str, Any], path: str, errors: list[str]) -> None:
    if "minimum" in schema and value < schema["minimum"]:
        errors.append(f"{path}: less than {schema['minimum']}")
    if "maximum" in schema and value > schema["maximum"]:
        errors.append(f"{path}: greater than {schema['maximum']}")
    if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
        errors.append(f"{path}: must be greater than {schema['exclusiveMinimum']}")
    if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
        errors.append(f"{path}: must be less than {schema['exclusiveMaximum']}")
