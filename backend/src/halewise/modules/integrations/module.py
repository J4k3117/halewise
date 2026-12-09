# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``integrations``."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

import structlog

from halewise.core.registry import ModuleSpec, ProcessKind
from halewise.core.runtime import Runtime
from halewise.modules.integrations.api import router
from halewise.modules.integrations.models import OAuthState, WithingsAccount, WithingsGroup
from halewise.modules.integrations.ports import WithingsService
from halewise.modules.integrations.service import WithingsServiceImpl, withings_config
from halewise.modules.integrations.tools import TOOLS

log = structlog.get_logger(__name__)

FIRST_SYNC_DELAY_S: Final = 60.0
"""Wait after the start before the first fetch (let the app settle)."""


async def sync_forever(runtime: Runtime, every_s: float, first_delay_s: float = FIRST_SYNC_DELAY_S) -> None:
    """Fetch the Withings weights every ``every_s`` seconds while the app runs (errors are logged, never raised)."""
    await asyncio.sleep(first_delay_s)
    while True:
        try:
            async with runtime.scope() as scope:
                service = WithingsServiceImpl(scope)
                if (await service.status()).connected:
                    result = await service.sync()
                    log.info("withings_synced", imported=result.imported, error=result.error)
        except Exception:
            log.exception("withings_sync_failed")
        await asyncio.sleep(every_s)


@asynccontextmanager
async def lifespan(runtime: Runtime, process: ProcessKind) -> AsyncIterator[None]:
    """Run the regular Withings fetch in the app process when the integration is configured."""
    config = withings_config(runtime.settings)
    task = (
        asyncio.create_task(sync_forever(runtime, config.sync_hours * 3600))
        if process == "app" and config
        else None
    )
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


MODULE = ModuleSpec(
    name="integrations",
    layer=4,
    router=router,
    models=(WithingsAccount, OAuthState, WithingsGroup),
    services={WithingsService: WithingsServiceImpl},
    tools=TOOLS,
    lifespan=lifespan,
)
