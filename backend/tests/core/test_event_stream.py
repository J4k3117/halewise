# SPDX-License-Identifier: AGPL-3.0-only

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date

import pytest
from pydantic import ValidationError

from halewise.contracts.events import CoachReviewCreated, DomainEvent, WorkoutFinished
from halewise.core.system import event_stream


async def test_event_stream_sends_events_and_a_heartbeat_when_idle() -> None:
    queue: asyncio.Queue[DomainEvent] = asyncio.Queue()

    @asynccontextmanager
    async def listener() -> AsyncIterator[asyncio.Queue[DomainEvent]]:
        yield queue

    stream = event_stream(listener(), heartbeat_s=0.01)
    assert await anext(stream) == b": ping\n\n"
    queue.put_nowait(WorkoutFinished(workout_id="w-1", day=date(2026, 11, 2)))
    chunk = await anext(stream)
    assert chunk.startswith(b"data: ")
    assert b'"type": "training.workout_finished"' in chunk
    await stream.aclose()


def test_coach_review_created_carries_session_and_iso_week() -> None:
    event = CoachReviewCreated(session_id="s-1", week="2026-W46")
    assert CoachReviewCreated.event_type() == "coach.review_created"
    assert event.model_dump(mode="json") == {
        "type": "coach.review_created",
        "sessionId": "s-1",
        "week": "2026-W46",
    }
    for week in ("2026-46", "2026-W00", "2026-W54", "26-W01"):
        with pytest.raises(ValidationError):
            CoachReviewCreated(session_id="s-1", week=week)
