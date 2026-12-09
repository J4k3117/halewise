# SPDX-License-Identifier: AGPL-3.0-only

"""OpenAPI generation shared by the app (``/api/openapi.json``) and ``make contracts``.

FastAPI only puts models into ``components.schemas`` that routes use as request or response models. Some
contracts are referenced only from hand-written response documentation - the SSE item types of streaming
endpoints and the problem+json error model. They are registered with :func:`register_schema`; when a document
references one, the builder lets FastAPI generate it through a temporary hidden route, so every schema in a
document comes from the same generator.

Schemas use the *input* flavour (``separate_input_output_schemas=False``): fields with defaults are optional.
That matches every wire format Halewise uses, including SSE parts encoded without ``null`` fields.
"""

import json
from collections.abc import Iterator, Sequence
from typing import Any, Final

from fastapi import APIRouter
from fastapi.openapi.utils import get_openapi
from starlette.routing import BaseRoute

REF_PREFIX: Final = "#/components/schemas/"
"""Prefix of schema references in OpenAPI documents."""

_SCHEMA_ROUTE_PREFIX: Final = "/__halewise_schema__/"
_EXTRA_SCHEMAS: dict[str, Any] = {}


def register_schema(name: str, type_: Any) -> str:
    """Register a type that documents may reference as ``#/components/schemas/<name>``.

    Args:
        name: Component name; must equal the name FastAPI derives for ``type_`` (the class or type-alias name).
        type_: Pydantic model or type alias.

    Returns:
        The reference string for use in OpenAPI fragments.

    Raises:
        ValueError: If ``name`` is already registered for a different type.
    """
    existing = _EXTRA_SCHEMAS.get(name)
    if existing is not None and existing is not type_:
        raise ValueError(f"schema name {name!r} is already registered")
    _EXTRA_SCHEMAS[name] = type_
    return REF_PREFIX + name


async def _schema_endpoint() -> None:  # pragma: no cover - never served
    return None


def _generate(
    title: str, version: str, routes: Sequence[BaseRoute], description: str | None, extra: Sequence[str]
) -> dict[str, Any]:
    holder = APIRouter()
    for name in extra:
        holder.add_api_route(
            f"{_SCHEMA_ROUTE_PREFIX}{name}",
            _schema_endpoint,
            methods=["GET"],
            response_model=_EXTRA_SCHEMAS[name],
            name=f"schema_{name}",
        )
    return get_openapi(
        title=title,
        version=version,
        description=description,
        routes=[*routes, *holder.routes],
        separate_input_output_schemas=False,
    )


def build_openapi(
    *, title: str, version: str, routes: Sequence[BaseRoute], description: str | None = None
) -> dict[str, Any]:
    """Generate an OpenAPI document including the registered schemas it references.

    Args:
        title: Document title.
        version: API version.
        routes: Routes to document.
        description: Optional description (Markdown).

    Returns:
        The OpenAPI document as a JSON-compatible dict (components sorted by name).

    Raises:
        ValueError: If the document references a schema that is neither generated nor registered.
    """
    extra: list[str] = []
    while True:
        document = _generate(title, version, routes, description, extra)
        schemas: dict[str, Any] = document.setdefault("components", {}).setdefault("schemas", {})
        missing = sorted({ref for ref in _iter_refs(document) if ref not in schemas})
        if not missing:
            break
        unknown = [name for name in missing if name not in _EXTRA_SCHEMAS]
        if unknown:
            raise ValueError(f"OpenAPI references unknown schemas: {', '.join(unknown)}")
        extra = sorted({*extra, *missing})
    document["paths"] = {
        path: item
        for path, item in document.get("paths", {}).items()
        if not path.startswith(_SCHEMA_ROUTE_PREFIX)
    }
    document["components"]["schemas"] = dict(sorted(document["components"]["schemas"].items()))
    return document


def _iter_refs(node: object) -> Iterator[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str) and value.startswith(REF_PREFIX):
                yield value.removeprefix(REF_PREFIX)
            else:
                yield from _iter_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_refs(item)


def dumps(document: dict[str, Any]) -> str:
    """Serialize a document deterministically (2-space indent, UTF-8, trailing newline)."""
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"
