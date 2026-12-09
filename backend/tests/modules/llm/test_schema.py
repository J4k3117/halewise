# SPDX-License-Identifier: AGPL-3.0-only

"""Finding JSON in model answers and checking it against a JSON schema (``halewise.modules.llm.schema``)."""

from typing import Any, Literal

import pytest
from pydantic import BaseModel, Field

from halewise.modules.llm.schema import MAX_ERRORS, extract_json, json_instruction, validate

MEAL: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "minLength": 1},
        "kcal": {"type": "number", "minimum": 0},
        "confidence": {"enum": ["low", "medium", "high"]},
        "items": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
        "note": {"type": ["string", "null"]},
    },
    "required": ["name", "kcal"],
    "additionalProperties": False,
}


@pytest.mark.parametrize(
    "text",
    [
        '{"a": 1}',
        '  {"a": 1}\n',
        'Hier ist die Schätzung:\n```json\n{"a": 1}\n```',
        '```\n{"a": 1}\n```',
        'Klar! {"a": 1} Guten Appetit.',
    ],
)
def test_json_is_found_in_the_answer(text: str) -> None:
    assert extract_json(text) == {"a": 1}


def test_an_answer_without_json_is_rejected() -> None:
    with pytest.raises(ValueError, match="no JSON"):
        extract_json("Das kann ich nicht schätzen.")


def test_a_valid_object_has_no_errors() -> None:
    value = {"name": "Skyr", "kcal": 126, "confidence": "high", "items": ["Skyr"], "note": None}
    assert validate(value, MEAL) == []


@pytest.mark.parametrize(
    ("value", "error"),
    [
        ({"kcal": 1}, "$.name: missing"),
        ({"name": "", "kcal": 1}, "$.name: shorter than 1 characters"),
        ({"name": "x", "kcal": "viel"}, "$.kcal: expected number"),
        ({"name": "x", "kcal": True}, "$.kcal: expected number"),
        ({"name": "x", "kcal": -5}, "$.kcal: less than 0"),
        (
            {"name": "x", "kcal": 1, "confidence": "sicher"},
            '$.confidence: must be one of ["low", "medium", "high"]',
        ),
        ({"name": "x", "kcal": 1, "items": [1]}, "$.items[0]: expected string"),
        ({"name": "x", "kcal": 1, "items": ["a", "b", "c", "d"]}, "$.items: more than 3 items"),
        ({"name": "x", "kcal": 1, "note": 3}, "$.note: expected string or null"),
        ({"name": "x", "kcal": 1, "extra": 1}, "$.extra: unknown property"),
        ([], "$: expected object"),
    ],
)
def test_violations_are_reported_with_their_path(value: Any, error: str) -> None:
    assert validate(value, MEAL) == [error]


def test_errors_are_capped() -> None:
    schema = {"type": "object", "required": [f"f{i}" for i in range(10)]}
    assert len(validate({}, schema)) == MAX_ERRORS


class Item(BaseModel):
    name: str
    grams: float = Field(gt=0)


class Estimate(BaseModel):
    items: list[Item]
    kind: Literal["meal", "snack"]
    comment: str | None = None


def test_pydantic_schemas_with_refs_and_any_of_are_supported() -> None:
    schema = Estimate.model_json_schema()
    good = {"items": [{"name": "Reis", "grams": 150}], "kind": "meal", "comment": None}
    assert validate(good, schema) == []
    bad = {"items": [{"name": "Reis", "grams": 0}], "kind": "brunch", "comment": 3}
    assert validate(bad, schema) == [
        "$.items[0].grams: must be greater than 0",
        '$.kind: must be one of ["meal", "snack"]',
        "$.comment: matches 0 of the anyOf options",
    ]


def test_one_of_needs_exactly_one_match() -> None:
    schema = {"oneOf": [{"type": "number"}, {"type": "integer"}]}
    assert validate(1.5, schema) == []
    assert validate(1, schema) == ["$: matches 2 of the oneOf options"]


def test_the_instruction_contains_the_schema() -> None:
    text = json_instruction({"type": "object", "properties": {"kcal": {"type": "number"}}})
    assert '"kcal"' in text
    assert "JSON" in text
