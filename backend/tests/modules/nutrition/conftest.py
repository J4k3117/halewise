# SPDX-License-Identifier: AGPL-3.0-only

"""Nutrition fixtures: a runtime with a frozen clock on a random far-away day (isolated from other tests' days)."""

import random
from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime, timedelta

import pytest

from halewise.core.clock import FrozenClock
from halewise.core.config import ALL_MODULES, Settings
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, Scope, build_runtime


@pytest.fixture
def today() -> date:
    """A random day in 2040-2049, so diary days of different tests do not overlap."""
    return date(2040, 1, 1) + timedelta(days=random.randrange(3650))


@pytest.fixture
def clock(today: date) -> FrozenClock:
    """Frozen at 08:00 local time (Europe/Berlin, UTC+1/+2) of :func:`today`."""
    return FrozenClock(datetime(today.year, today.month, today.day, 6, 30, tzinfo=UTC))


@pytest.fixture
async def frozen_runtime(
    make_settings: Callable[..., Settings], database_url: str, clock: FrozenClock
) -> AsyncIterator[Runtime]:
    """Runtime (demo profile, all modules) whose clock stands still."""
    specs = load_modules(ALL_MODULES)
    import_adapter_modules(specs)
    runtime = build_runtime(make_settings(database_url=database_url), specs, clock=clock)
    try:
        yield runtime
    finally:
        await runtime.aclose()


@pytest.fixture
async def scope(frozen_runtime: Runtime) -> AsyncIterator[Scope]:
    """A unit of work on :func:`frozen_runtime` that is rolled back at the end."""
    async with frozen_runtime.sessions() as session:
        yield Scope(runtime=frozen_runtime, session=session)
        await session.rollback()
