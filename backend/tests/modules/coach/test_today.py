# SPDX-License-Identifier: AGPL-3.0-only

"""One chat per day: today's session in the user's time zone (Europe/Berlin in the demo profile)."""

import random
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta

import pytest

from halewise.core.clock import FrozenClock
from halewise.core.config import ALL_MODULES, Settings
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, Scope, build_runtime
from halewise.modules.coach.ports import CoachService, CoachSessionIn


@pytest.fixture
def clock() -> FrozenClock:
    """A random winter day in 2050-2059 (UTC+1 in Berlin), 21:00 UTC, isolated from other tests' sessions."""
    day = datetime(2050, 1, 1, 21, 0, tzinfo=UTC) + timedelta(days=random.randrange(3650))
    while day.month not in (12, 1, 2):
        day += timedelta(days=30)
    return FrozenClock(day)


@pytest.fixture
async def scope(
    make_settings: Callable[..., Settings], database_url: str, clock: FrozenClock
) -> AsyncIterator[Scope]:
    specs = load_modules(ALL_MODULES)
    import_adapter_modules(specs)
    runtime: Runtime = build_runtime(make_settings(database_url=database_url), specs, clock=clock)
    try:
        async with runtime.sessions() as session:
            yield Scope(runtime=runtime, session=session)
            await session.rollback()
    finally:
        await runtime.aclose()


async def test_the_same_day_keeps_its_chat_and_a_new_day_starts_one(scope: Scope, clock: FrozenClock) -> None:
    service = scope.service(CoachService)
    first = await service.today_session()
    clock.advance(hours=2)  # 23:00 UTC = 00:00 in Berlin: already the next local day
    assert (await service.today_session()).id != first.id

    second = await service.today_session()
    clock.advance(hours=20)  # still the same local day
    assert (await service.today_session()).id == second.id
    sessions = [session.id for session in await service.list_sessions(limit=200)]
    assert {first.id, second.id} <= set(sessions)


async def test_the_newest_session_of_today_wins(scope: Scope, clock: FrozenClock) -> None:
    service = scope.service(CoachService)
    clock.advance(hours=4)  # 01:00 local of the next day
    older = await service.create_session(CoachSessionIn(title="früh"))
    clock.advance(hours=1)
    newer = await service.create_session(CoachSessionIn(title="später"))
    today = await service.today_session()
    assert today.id == newer.id != older.id


async def test_a_session_from_a_later_day_is_not_today(scope: Scope, clock: FrozenClock) -> None:
    service = scope.service(CoachService)
    clock.advance(hours=48)
    later = await service.create_session(CoachSessionIn(title="später"))
    clock.advance(hours=-48)
    assert (await service.today_session()).id != later.id
