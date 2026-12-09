# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP helpers for module routers: dependencies, SSE responses and OpenAPI fragments.

Typical module router::

    router = APIRouter(tags=["body"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES)


    def get_service(scope: ScopeDep) -> BodyService:
        return scope.service(BodyService)
"""

import asyncio
import contextlib
from collections.abc import AsyncIterable, AsyncIterator, Mapping
from typing import Annotated, Any, Final

from fastapi import Depends, Request
from fastapi.routing import APIRoute
from starlette.responses import StreamingResponse

from halewise import __version__
from halewise.contracts.errors import PROBLEM_MEDIA_TYPE, Problem
from halewise.contracts.stream import (
    HEARTBEAT,
    HEARTBEAT_INTERVAL_S,
    SSE_MEDIA_TYPE,
    UI_MESSAGE_STREAM_HEADERS,
)
from halewise.core.openapi import register_schema
from halewise.core.runtime import Runtime, Scope

USER_AGENT: Final = f"Halewise/{__version__} (self-hosted)"
"""User agent of outgoing HTTP requests (external APIs ask apps to identify themselves)."""

# --------------------------------------------------------------------------------------------------
# Dependencies
# --------------------------------------------------------------------------------------------------


def get_runtime(request: Request) -> Runtime:
    """Return the runtime attached to the app by ``create_app``.

    Raises:
        RuntimeError: If the app was not built with ``halewise.app.create_app``.
    """
    runtime = getattr(request.app.state, "runtime", None)
    if not isinstance(runtime, Runtime):
        raise RuntimeError("no Halewise runtime on app.state (build the app with halewise.app.create_app)")
    return runtime


RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
"""The process-wide runtime."""


async def get_scope(runtime: RuntimeDep) -> AsyncIterator[Scope]:
    """Open a unit of work for the request; it commits before the response is sent."""
    async with runtime.scope() as scope:
        yield scope


ScopeDep = Annotated[Scope, Depends(get_scope, scope="function")]
"""Unit of work of the current request (one transaction)."""


def operation_id(route: APIRoute) -> str:
    """Generate readable OpenAPI operation IDs: ``<tag>_<function name>``, e.g. ``body_list_weights``."""
    tag = route.tags[0] if route.tags else "api"
    return f"{tag}_{route.name}"


# --------------------------------------------------------------------------------------------------
# Server-Sent Events
# --------------------------------------------------------------------------------------------------


async def with_heartbeat(
    source: AsyncIterable[bytes], interval_s: float = HEARTBEAT_INTERVAL_S
) -> AsyncIterator[bytes]:
    """Forward an SSE byte stream and insert :data:`~halewise.contracts.stream.HEARTBEAT` while it is idle.

    Args:
        source: Encoded SSE events.
        interval_s: Idle time after which a heartbeat comment is sent.

    Yields:
        The source's chunks with heartbeats in between.
    """
    iterator = aiter(source)
    pending: asyncio.Task[bytes] | None = None
    try:
        while True:
            if pending is None:
                pending = asyncio.ensure_future(anext(iterator))
            done, _ = await asyncio.wait({pending}, timeout=interval_s)
            if not done:
                yield HEARTBEAT
                continue
            task, pending = pending, None
            try:
                chunk = task.result()
            except StopAsyncIteration:
                return
            yield chunk
    finally:
        if pending is not None:
            pending.cancel()
            with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration):
                await pending


class EventStreamResponse(StreamingResponse):
    """``text/event-stream`` response with anti-buffering headers and optional heartbeats.

    Args:
        content: Encoded SSE events.
        status_code: HTTP status.
        headers: Extra headers (override the defaults).
        heartbeat_s: Heartbeat interval; ``None`` disables heartbeats.
    """

    media_type = SSE_MEDIA_TYPE

    def __init__(
        self,
        content: AsyncIterable[bytes],
        *,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
        heartbeat_s: float | None = HEARTBEAT_INTERVAL_S,
    ) -> None:
        merged = {"Content-Type": SSE_MEDIA_TYPE, "Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        merged.update(headers or {})
        body = with_heartbeat(content, heartbeat_s) if heartbeat_s else content
        super().__init__(body, status_code=status_code, headers=merged, media_type=SSE_MEDIA_TYPE)


class UIMessageStreamResponse(EventStreamResponse):
    """SSE response carrying an AI SDK UI message stream (adds ``x-vercel-ai-ui-message-stream: v1``)."""

    def __init__(
        self,
        content: AsyncIterable[bytes],
        *,
        status_code: int = 200,
        heartbeat_s: float | None = HEARTBEAT_INTERVAL_S,
    ) -> None:
        super().__init__(
            content, status_code=status_code, headers=UI_MESSAGE_STREAM_HEADERS, heartbeat_s=heartbeat_s
        )


# --------------------------------------------------------------------------------------------------
# OpenAPI fragments
# --------------------------------------------------------------------------------------------------
PROBLEM_RESPONSES: Final[dict[int | str, dict[str, Any]]] = {
    "default": {
        "description": "Error as RFC 9457 problem details",
        "content": {PROBLEM_MEDIA_TYPE: {"schema": {"$ref": register_schema("Problem", Problem)}}},
    }
}
"""``responses=`` entry documenting problem+json errors for every operation of a router."""


def sse_responses(item_name: str, item_type: Any, *, description: str) -> dict[int | str, dict[str, Any]]:
    """Document a ``text/event-stream`` 200 response whose ``data:`` lines carry JSON of ``item_type``.

    The fragment follows the OpenAPI 3.2 ``itemSchema`` convention (as FastAPI does for its native SSE).

    Args:
        item_name: Component name of the item schema (e.g. ``"StreamPart"``).
        item_type: Type of one event payload.
        description: Response description.

    Returns:
        A dict for the ``responses=`` argument of a route decorator.
    """
    ref = register_schema(item_name, item_type)
    item_schema = {
        "type": "object",
        "required": ["data"],
        "properties": {
            "data": {
                "type": "string",
                "contentMediaType": "application/json",
                "contentSchema": {"$ref": ref},
            },
            "event": {"type": "string"},
            "id": {"type": "string"},
            "retry": {"type": "integer", "minimum": 0},
        },
    }
    return {200: {"description": description, "content": {SSE_MEDIA_TYPE: {"itemSchema": item_schema}}}}
