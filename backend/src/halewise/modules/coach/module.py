# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``coach``."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog

from halewise.core.registry import ModuleSpec, ProcessKind
from halewise.core.runtime import Runtime
from halewise.modules.coach.api import router
from halewise.modules.coach.models import (
    CoachMessageRow,
    CoachReviewRow,
    CoachReviewSettingsRow,
    CoachSessionRow,
)
from halewise.modules.coach.ports import CoachService
from halewise.modules.coach.reviews import CHECK_EVERY_S, FIRST_CHECK_DELAY_S, RETRY_AFTER_FAILURE_S
from halewise.modules.coach.service import CoachServiceImpl
from halewise.modules.coach.tools import TOOLS

log = structlog.get_logger(__name__)


async def review_forever(
    runtime: Runtime,
    every_s: float = CHECK_EVERY_S,
    first_delay_s: float = FIRST_CHECK_DELAY_S,
    retry_after_s: float = RETRY_AFTER_FAILURE_S,
) -> None:
    """Write due weekly reviews while the app runs (errors are logged, never raised; then a longer pause)."""
    await asyncio.sleep(first_delay_s)
    while True:
        pause = every_s
        try:
            async with runtime.scope() as scope:
                review = await CoachServiceImpl(scope).run_due_review()
            if review is not None:
                log.info("coach_review_written", week=review.week)
        except Exception:
            log.exception("coach_review_failed")
            pause = max(every_s, retry_after_s)
        await asyncio.sleep(pause)


@asynccontextmanager
async def lifespan(runtime: Runtime, process: ProcessKind) -> AsyncIterator[None]:
    """Check for due weekly reviews in the app process only (the worker and CLI commands write none)."""
    task = asyncio.create_task(review_forever(runtime)) if process == "app" else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


MODULE = ModuleSpec(
    name="coach",
    layer=6,
    router=router,
    models=(CoachSessionRow, CoachMessageRow, CoachReviewRow, CoachReviewSettingsRow),
    services={CoachService: CoachServiceImpl},
    tools=TOOLS,
    lifespan=lifespan,
)
