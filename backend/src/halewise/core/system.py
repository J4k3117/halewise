# SPDX-License-Identifier: AGPL-3.0-only

"""System endpoints: health, capabilities and the domain event stream for the UI."""

import asyncio
import json
import os
from collections.abc import AsyncGenerator, Mapping
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from typing import Final

from fastapi import APIRouter, Response
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError

from halewise import __version__
from halewise.contracts.base import ContractModel
from halewise.contracts.events import DomainEvent
from halewise.core.db import ping
from halewise.core.http import PROBLEM_RESPONSES, EventStreamResponse, RuntimeDep, operation_id

router = APIRouter(
    prefix="/system", tags=["system"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES
)


BUILD_ENV_VARS = {
    "branch": "HALEWISE_GIT_BRANCH",
    "commit": "HALEWISE_GIT_SHA",
    "built_at": "HALEWISE_BUILT_AT",
}
"""Environment variables the image build sets (``deploy/Dockerfile`` build args)."""


class BuildInfo(ContractModel):
    """Where the running code comes from; every field is ``None`` outside a built image (a local run)."""

    branch: str | None = None
    """Git branch the image was built from, e.g. ``dev`` or ``main``."""
    commit: str | None = None
    """Full commit SHA."""
    built_at: datetime | None = None
    """Build time (ISO 8601)."""


def build_info(environ: Mapping[str, str] | None = None) -> BuildInfo:
    """Read the build information from the environment (empty or malformed values count as unknown)."""
    env = os.environ if environ is None else environ
    values = {field: (env.get(name) or "").strip() or None for field, name in BUILD_ENV_VARS.items()}
    built_at: datetime | None = None
    if values["built_at"] is not None:
        try:
            built_at = datetime.fromisoformat(values["built_at"])
        except ValueError:
            built_at = None
    return BuildInfo(branch=values["branch"], commit=values["commit"], built_at=built_at)


class Health(ContractModel):
    """Liveness and database reachability."""

    status: str
    """``ok`` or ``degraded``."""
    version: str
    profile: str
    database: bool
    build: BuildInfo = Field(default_factory=BuildInfo)
    """Branch, commit and build time of the running image (shown in the UI, checked by the auto-deploy)."""


class PortInfo(ContractModel):
    """Resolution status of one adapter port."""

    port: str
    selected: str | None
    adapters: list[str]
    error: str | None = None


class ToolInfo(ContractModel):
    """An assistant tool the coach can use."""

    name: str
    description: str
    mutates: bool


class Capabilities(ContractModel):
    """What this instance offers: enabled modules, adapters and assistant tools."""

    version: str
    profile: str
    modules: list[str]
    ports: list[PortInfo] = Field(default_factory=list)
    tools: list[ToolInfo] = Field(default_factory=list)


@router.get("/health")
async def health(runtime: RuntimeDep, response: Response) -> Health:
    """Report liveness; answers 503 when the database is unreachable (used by the deploy smoke test)."""
    try:
        await ping(runtime.engine)
        database = True
    except (SQLAlchemyError, OSError):
        database = False
        response.status_code = 503
    return Health(
        status="ok" if database else "degraded",
        version=__version__,
        profile=runtime.settings.profile,
        database=database,
        build=build_info(),
    )


@router.get("/capabilities")
async def capabilities(runtime: RuntimeDep) -> Capabilities:
    """List enabled modules, adapter selection per port and the assistant tools."""
    ports = [
        PortInfo(
            port=status.port,
            selected=status.selected,
            adapters=[entry.name for entry in status.adapters],
            error=status.error,
        )
        for status in runtime.adapters.describe()
        if status.port.split(".", 1)[0] in runtime.module_names
    ]
    tools = [
        ToolInfo(name=tool.name, description=tool.description, mutates=tool.mutates)
        for tool in runtime.tools.specs()
    ]
    return Capabilities(
        version=__version__,
        profile=runtime.settings.profile,
        modules=runtime.module_names,
        ports=ports,
        tools=tools,
    )


@router.get(
    "/events",
    response_class=EventStreamResponse,
    responses={200: {"description": "Domain events as SSE (`data:` = event JSON with `type`)"}},
)
async def events(runtime: RuntimeDep) -> EventStreamResponse:
    """Stream domain events so the UI can refresh affected views (with a heartbeat comment when idle)."""
    return EventStreamResponse(event_stream(runtime.events.listen()))


HEARTBEAT_S: Final = 20.0
"""Seconds without an event after which the stream sends a ``: ping`` comment (keeps proxies from closing it)."""


async def event_stream(
    listener: AbstractAsyncContextManager[asyncio.Queue[DomainEvent]], heartbeat_s: float = HEARTBEAT_S
) -> AsyncGenerator[bytes]:
    """Encode delivered events as SSE ``data:`` lines; send a comment line after ``heartbeat_s`` of silence.

    Args:
        listener: Live listener of the event hub (``EventHub.listen()``).
        heartbeat_s: Idle time before a heartbeat.

    Yields:
        SSE chunks: ``data: <event JSON>`` or the heartbeat ``: ping``.
    """
    async with listener as queue:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=heartbeat_s)
            except TimeoutError:
                yield b": ping\n\n"
                continue
            payload = json.dumps(event.model_dump(mode="json"), ensure_ascii=False)
            yield f"data: {payload}\n\n".encode()
