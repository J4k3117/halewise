# SPDX-License-Identifier: AGPL-3.0-only

"""Weekly review: schedule (fixed clock), catch-up after a restart, message layout, API and settings."""

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select

from halewise.contracts.events import CoachReviewCreated
from halewise.contracts.stream import TextMessagePart
from halewise.core.clock import FrozenClock
from halewise.core.config import ALL_MODULES, Settings
from halewise.core.errors import ConflictError, UnavailableError
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, build_runtime
from halewise.modules.coach.models import CoachReviewRow, CoachReviewSettingsRow, CoachSessionRow
from halewise.modules.coach.module import review_forever
from halewise.modules.coach.ports import CoachService, ReviewSettings
from halewise.modules.coach.reviews import (
    ReviewDraft,
    due_week,
    iso_week,
    last_slot,
    render_review,
    review_task,
    reviewed_week,
)
from halewise.modules.coach.service import CoachServiceImpl
from halewise.modules.insights.ports import MacroTargets, WeekNutrition, WeekReview, WeekTraining, WeekWeight
from halewise.modules.llm.adapters.fake import FakeReply, scripted

BERLIN = ZoneInfo("Europe/Berlin")
SUNDAY_EVENING = time(19, 0)
# Sunday, 2050-11-13 (ISO week 2050-W45); Berlin is UTC+1 in November
SUNDAY_1859 = datetime(2050, 11, 13, 17, 59, tzinfo=UTC)
DRAFT = {
    "fazit": "Starke Woche – drei Einheiten und dein Trend fällt.",
    "training": "Drei von vier Einheiten, Bankdrücken mit neuem Rekord.",
    "ernaehrung": "Protein meist im Ziel.",
    "koerper": "Der Trend sinkt um 0,4 kg.",
    "punkte": ["Vierte Einheit am Freitag.", "Mehr Gemüse am Abend.", "Täglich wiegen."],
}


def test_the_newest_passed_slot_decides_the_week() -> None:
    saturday = datetime(2050, 11, 12, 20, 0, tzinfo=BERLIN)
    assert last_slot(saturday, 6, SUNDAY_EVENING) == datetime(2050, 11, 6, 19, 0, tzinfo=BERLIN)
    sunday = datetime(2050, 11, 13, 19, 0, tzinfo=BERLIN)
    assert last_slot(sunday, 6, SUNDAY_EVENING) == sunday
    # Sunday reviews its own week, Monday the previous one
    assert due_week(sunday, 6, SUNDAY_EVENING) == date(2050, 11, 7)
    assert due_week(datetime(2050, 11, 14, 9, 0, tzinfo=BERLIN), 0, time(8, 0)) == date(2050, 11, 7)
    assert reviewed_week(date(2050, 11, 11)) == date(2050, 11, 7)  # Friday
    assert reviewed_week(date(2050, 11, 10)) == date(2050, 10, 31)  # Thursday
    assert iso_week(date(2050, 11, 7)) == "2050-W45"
    assert iso_week(date(2026, 12, 28)) == "2026-W53"


def _numbers(*, training: bool = True) -> WeekReview:
    return WeekReview(
        week_start=date(2050, 11, 7),
        week_end=date(2050, 11, 13),
        iso_week=45,
        days_elapsed=7,
        training=WeekTraining(workouts=3, planned=4, volume=[], records=[], exercises=[])
        if training
        else None,
        nutrition=WeekNutrition(
            days_logged=6,
            protein_goal_days=4,
            avg_kcal=2150.4,
            budget=MacroTargets(kcal=2200, protein=150, carbs=250, fat=70),
            days=[],
        ),
        weight=WeekWeight(measurements=5, start_kg=82.1, end_kg=81.65, change_kg=-0.45),
    )


def test_the_message_has_english_headings_and_numbers_by_default() -> None:
    text = render_review(ReviewDraft.model_validate(DRAFT), _numbers())
    blocks = text.split("\n\n")
    assert blocks[0] == "Summary: Starke Woche – drei Einheiten und dein Trend fällt."
    assert blocks[1].startswith("Training\n3 of 4 workouts\n")
    assert blocks[2].startswith(
        "Nutrition\n6 of 7 days logged · avg 2,150 kcal (goal 2,200) · protein goal on 4"
    )
    assert blocks[3].startswith("Weight and body\nTrend 82.1 → 81.7 kg (-0.5 kg) · 5 measurements")
    assert blocks[4].startswith("3 points for next week\n1. Vierte Einheit am Freitag.")
    assert "write all texts in English" in review_task(_numbers())
    assert "Aufgabe jetzt" in review_task(_numbers(), "de")


def test_the_message_has_the_conclusion_numbers_and_three_points() -> None:
    text = render_review(ReviewDraft.model_validate(DRAFT), _numbers(), "de")
    blocks = text.split("\n\n")
    assert blocks[0] == "Fazit: Starke Woche – drei Einheiten und dein Trend fällt."
    assert blocks[1] == "Training\n3 von 4 Einheiten\nDrei von vier Einheiten, Bankdrücken mit neuem Rekord."
    assert blocks[2].startswith(
        "Ernährung\n6 von 7 Tagen erfasst · Ø 2.150 kcal (Ziel 2.200) · Protein-Ziel an 4"
    )
    assert blocks[3].startswith("Gewicht und Körper\nTrend 82,1 → 81,7 kg (-0,5 kg) · 5 Messungen")
    assert blocks[4] == (
        "3 Punkte für nächste Woche\n1. Vierte Einheit am Freitag.\n2. Mehr Gemüse am Abend.\n3. Täglich wiegen."
    )


def test_empty_model_fields_fall_back_to_the_numbers() -> None:
    draft = ReviewDraft(fazit=" ", punkte=["", "Eigener Punkt", ""])
    text = render_review(draft, _numbers(training=False), "de")
    assert text.startswith("Fazit: KW 45: 6 von 7 Tagen erfasst")
    assert "\n\nTraining\n" not in text  # module switched off
    assert "2. Eigener Punkt" in text
    assert "1. Plane deine Trainingstage" in text
    english = render_review(draft, _numbers(training=False))
    assert english.startswith("Summary: Week 45: 6 of 7 days logged")
    assert "1. Schedule your training days" in english


@pytest.fixture
async def frozen(
    make_settings: Callable[..., Settings], database_url: str
) -> AsyncIterator[tuple[Runtime, FrozenClock]]:
    """Runtime at Sunday 18:59 Berlin with no reviews and the default schedule."""
    specs = load_modules(ALL_MODULES)
    import_adapter_modules(specs)
    clock = FrozenClock(SUNDAY_1859)
    runtime = build_runtime(make_settings(database_url=database_url), specs, clock=clock)
    async with runtime.scope() as scope:
        await scope.session.execute(delete(CoachReviewRow))
        await scope.session.execute(delete(CoachReviewSettingsRow))
    try:
        yield runtime, clock
    finally:
        await runtime.aclose()


async def _run_due(runtime: Runtime) -> str | None:
    async with runtime.scope() as scope:
        review = await CoachServiceImpl(scope).run_due_review()
    return review.week if review is not None else None


async def test_the_review_comes_on_sunday_at_seven_once_per_week(frozen: tuple[Runtime, FrozenClock]) -> None:
    runtime, clock = frozen
    # first start: last week's review was missed (app was not running) -> caught up right away
    assert await _run_due(runtime) == "2050-W44"
    assert await _run_due(runtime) is None
    clock.advance(seconds=59)  # 18:59:59 local
    assert await _run_due(runtime) is None
    async with runtime.events.listen() as events:
        clock.advance(seconds=1)  # 19:00 local
        with scripted(FakeReply(data=DRAFT)):
            assert await _run_due(runtime) == "2050-W45"
        event = events.get_nowait()
    assert await _run_due(runtime) is None
    clock.advance(hours=30)  # Monday night: still nothing new
    assert await _run_due(runtime) is None

    assert isinstance(event, CoachReviewCreated)
    assert event.week == "2050-W45"
    async with runtime.scope() as scope:
        service = scope.service(CoachService)
        latest = await service.latest_review()
        assert latest is not None
        assert (latest.week, latest.session_id, latest.read_at) == ("2050-W45", event.session_id, None)
        assert latest.summary == DRAFT["fazit"]
        session = await service.get_session(event.session_id)
        assert session.title == "Weekly review week 45"
        (message,) = await service.messages(event.session_id)
        assert message.role == "assistant"
        text = next(part.text for part in message.parts if isinstance(part, TextMessagePart))
        assert text.startswith(f"Summary: {DRAFT['fazit']}")
        assert "3 points for next week\n1. Vierte Einheit am Freitag." in text


async def test_the_time_is_configurable_and_can_be_switched_off(frozen: tuple[Runtime, FrozenClock]) -> None:
    runtime, _clock = frozen
    async with runtime.scope() as scope:
        service = scope.service(CoachService)
        assert await service.review_settings() == ReviewSettings(enabled=True, weekday=6, time="19:00")
        await service.update_review_settings(ReviewSettings(enabled=False, weekday=6, time="19:00"))
    assert await _run_due(runtime) is None
    async with runtime.scope() as scope:
        await scope.service(CoachService).update_review_settings(ReviewSettings(weekday=6, time="18:30"))
    assert await _run_due(runtime) == "2050-W45"  # 18:59 is after 18:30


async def test_a_failing_model_leaves_no_session_and_is_retried(frozen: tuple[Runtime, FrozenClock]) -> None:
    runtime, _ = frozen
    async with runtime.scope() as scope:
        before = await scope.session.scalar(select(func.count()).select_from(CoachSessionRow))
    with scripted(FakeReply(unavailable="Kein Modell erreichbar.")), pytest.raises(UnavailableError):
        await _run_due(runtime)
    async with runtime.scope() as scope:
        assert await scope.session.scalar(select(func.count()).select_from(CoachSessionRow)) == before
        assert await scope.service(CoachService).latest_review() is None
    assert await _run_due(runtime) == "2050-W44"


async def test_a_deleted_review_session_is_not_written_again(frozen: tuple[Runtime, FrozenClock]) -> None:
    runtime, _ = frozen
    assert await _run_due(runtime) == "2050-W44"
    async with runtime.scope() as scope:
        service = scope.service(CoachService)
        latest = await service.latest_review()
        assert latest is not None
        assert latest.session_id is not None
        await service.delete_session(latest.session_id)
    assert await _run_due(runtime) is None
    async with runtime.scope() as scope:
        latest = await scope.service(CoachService).latest_review()
        assert latest is not None
        assert latest.session_id is None
        with pytest.raises(ConflictError):
            await scope.service(CoachService).create_review(date(2050, 11, 9))


async def test_the_loop_writes_the_due_review(frozen: tuple[Runtime, FrozenClock]) -> None:
    runtime, _ = frozen
    task = asyncio.create_task(review_forever(runtime, every_s=0.01, first_delay_s=0))
    try:
        for _ in range(500):
            async with runtime.scope() as scope:
                if await scope.service(CoachService).latest_review() is not None:
                    break
            await asyncio.sleep(0.01)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    async with runtime.scope() as scope:
        latest = await scope.service(CoachService).latest_review()
    assert latest is not None
    assert latest.week == "2050-W44"


async def test_review_endpoints(client: AsyncClient, runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        await scope.session.execute(delete(CoachReviewRow))
    settings = await client.get("/api/coach/review-settings")
    assert settings.status_code == 200
    changed = await client.put(
        "/api/coach/review-settings", json={"enabled": True, "weekday": 5, "time": "20:15"}
    )
    assert changed.json() == {"enabled": True, "weekday": 5, "time": "20:15"}
    invalid = await client.put("/api/coach/review-settings", json={"weekday": 7, "time": "25:00"})
    assert invalid.status_code == 422

    assert (await client.get("/api/coach/reviews/latest")).json() is None
    created = await client.post("/api/coach/reviews", headers={"X-Halewise": "1"})
    assert created.status_code == 201, created.text
    latest = created.json()
    again = await client.post("/api/coach/reviews", headers={"X-Halewise": "1"})
    assert again.status_code == 409
    assert latest["sessionId"]
    assert latest["summary"]
    fetched = (await client.get("/api/coach/reviews/latest")).json()
    assert fetched["id"] == latest["id"]

    read = await client.post(f"/api/coach/reviews/{latest['id']}/read", headers={"X-Halewise": "1"})
    assert read.status_code == 200
    assert read.json()["readAt"] is not None
    missing = await client.post(f"/api/coach/reviews/{uuid4()}/read", headers={"X-Halewise": "1"})
    assert missing.status_code == 404

    # the user answers right in the review's session
    body = {"clientMessageId": "review-answer", "text": "Danke! 81,5 kg heute."}
    turn = await client.post(f"/api/coach/sessions/{latest['sessionId']}/turns", json=body)
    assert turn.status_code == 200
    messages = (await client.get(f"/api/coach/sessions/{latest['sessionId']}/messages")).json()
    assert [message["role"] for message in messages][:3] == ["assistant", "user", "assistant"]
