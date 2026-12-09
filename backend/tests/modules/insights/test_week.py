# SPDX-License-Identifier: AGPL-3.0-only

"""Week review: one week Monday to Sunday (a frozen clock in 2013 keeps it apart from other tests' data)."""

import base64
from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime

import pytest
from httpx import AsyncClient

from halewise.core.clock import FrozenClock
from halewise.core.config import ALL_MODULES, Settings
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, build_runtime
from halewise.modules.body.ports import AssessmentIn, BodyService, PhotoIn, TrendPoint, WeightIn
from halewise.modules.exercises.ports import ExerciseService
from halewise.modules.exercises.seed import seed_exercises
from halewise.modules.foods.ports import FoodService
from halewise.modules.insights.ports import InsightService
from halewise.modules.insights.service import exercise_trend, monday_of, week_records, weight_change
from halewise.modules.insights.tools import WeekArgs, get_week
from halewise.modules.llm.adapters.fake import FakeReply, scripted
from halewise.modules.nutrition.ports import EntryIn, NutritionService
from halewise.modules.training.ports import (
    ExercisePoint,
    PlanIn,
    RoutineExerciseIn,
    RoutineIn,
    SetUpdate,
    TrainingService,
    WorkoutStart,
)

MONDAY = date(2013, 3, 4)
WEDNESDAY = datetime(2013, 3, 6, 12, 0, tzinfo=UTC)
JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x01" * 16).decode()
ASSESSMENT = {
    "kfaVon": 18,
    "kfaBis": 20,
    "richtung": "besser",
    "empfehlung": "diaet_weiter",
    "begruendung": "Bauch flacher als vor vier Wochen.",
}


def _point(day: int, e1rm: float, volume: float, heaviest: float = 60) -> ExercisePoint:
    return ExercisePoint(
        workout_id=f"w{day}",
        day=date(2013, 3, day),
        best_weight_kg=heaviest,
        best_reps=8,
        estimated_1rm_kg=e1rm,
        volume_kg=volume,
    )


def _trend(day: date, kg: float) -> TrendPoint:
    return TrendPoint(day=day, scale_kg=kg, trend_kg=kg)


def test_monday_of() -> None:
    assert monday_of(date(2013, 3, 4)) == MONDAY
    assert monday_of(date(2013, 3, 10)) == MONDAY  # Sunday belongs to the week before the next Monday
    assert monday_of(date(2013, 3, 11)) == date(2013, 3, 11)


def test_exercise_trend_uses_1rm_then_volume_with_tolerance() -> None:
    assert exercise_trend(_point(5, 80, 1000), _point(1, 78, 1000)) == "up"
    assert exercise_trend(_point(5, 77, 1000), _point(1, 80, 1000)) == "down"
    assert exercise_trend(_point(5, 80.4, 1000), _point(1, 80, 1000)) == "flat"
    assert exercise_trend(_point(5, 80, 1200), _point(1, 80, 1000)) == "up"  # same strength, more volume


def test_week_records_need_an_earlier_session_and_must_beat_it() -> None:
    week = [_point(5, 80, 1000, heaviest=60)]
    assert week_records("x", "Bank", [], week) == []  # a first session is no record
    records = week_records("x", "Bank", [_point(1, 78, 1000, heaviest=60)], week)
    assert [(item.kind, item.value, item.previous) for item in records] == [("estimated_1rm", 80, 78)]


def test_weight_change_from_the_end_of_last_week() -> None:
    points = [_trend(date(2013, 2, 25), 81.0), _trend(date(2013, 3, 3), 80.5), _trend(date(2013, 3, 7), 80.0)]
    result = weight_change(points, MONDAY, date(2013, 3, 10))
    assert (result.start_day, result.end_day, result.measurements) == (date(2013, 3, 3), date(2013, 3, 7), 1)
    assert result.change_kg == -0.5
    assert result.rate_kg_week == -0.88  # -0.5 kg in 4 days, scaled to a week
    empty = weight_change(points, date(2013, 3, 11), date(2013, 3, 17))
    assert (empty.measurements, empty.end_kg, empty.change_kg) == (0, None, None)
    alone = weight_change([_trend(date(2013, 3, 5), 80.0)], MONDAY, date(2013, 3, 10))
    assert (alone.start_kg, alone.end_kg, alone.change_kg) == (80.0, 80.0, None)


@pytest.fixture
async def frozen_runtime(
    make_settings: Callable[..., Settings], database_url: str
) -> AsyncIterator[tuple[Runtime, FrozenClock]]:
    specs = load_modules(ALL_MODULES)
    import_adapter_modules(specs)
    clock = FrozenClock(WEDNESDAY)
    runtime = build_runtime(make_settings(database_url=database_url), specs, clock=clock)
    try:
        yield runtime, clock
    finally:
        await runtime.aclose()


async def _bench_workout(training: TrainingService, routine_id: str, weight_kg: float) -> None:
    workout = await training.start_workout(WorkoutStart(routine_id=routine_id))
    for item in workout.exercises[0].sets:
        await training.update_set(item.id, SetUpdate(weight_kg=weight_kg, reps=8, done=True))
    await training.finish_workout(workout.id)


async def test_week_review_of_training_nutrition_and_weight(
    frozen_runtime: tuple[Runtime, FrozenClock],
) -> None:
    runtime, clock = frozen_runtime
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
        bench = (await scope.service(ExerciseService).search("Bankdrücken", limit=1))[0]
        training = scope.service(TrainingService)
        plan = await training.create_plan(PlanIn(name="Wochen-Test", active=True))
        routine = await training.create_routine(
            plan.id,
            RoutineIn(name="Brust", exercises=[RoutineExerciseIn(exercise_id=bench.id, target_sets=3)]),
        )
        await training.create_routine(plan.id, RoutineIn(name="Beine"))
        body = scope.service(BodyService)
        for day, kg, fat in ((25, 81.0, 21.0), (28, 80.6, 20.8)):
            await body.add_weight(
                WeightIn(weight_kg=kg, body_fat_pct=fat, measured_at=datetime(2013, 2, day, 7, tzinfo=UTC))
            )
        await body.add_weight(
            WeightIn(weight_kg=80.0, body_fat_pct=20.4, measured_at=datetime(2013, 3, 5, 7, tzinfo=UTC))
        )
        # "back": no earlier photo of that pose in the shared test database (it would be the reference)
        await body.add_photo(PhotoIn(pose="back", image=JPEG, day=date(2013, 3, 5)))
        skyr = (await scope.service(FoodService).search("Skyr"))[0]
        nutrition = scope.service(NutritionService)
        await nutrition.add_entry(EntryIn(food_id=skyr.id, day=date(2013, 3, 4), amount_g=5000))
        await nutrition.add_entry(EntryIn(food_id=skyr.id, day=date(2013, 3, 6), amount_g=50))

    async with runtime.scope() as scope:  # the photo file is stored on commit
        with scripted(FakeReply(data=ASSESSMENT)):
            await scope.service(BodyService).assess_photos(AssessmentIn(day=date(2013, 3, 5)))

    clock.set(datetime(2013, 2, 27, 12, tzinfo=UTC))  # last week
    async with runtime.scope() as scope:
        await _bench_workout(scope.service(TrainingService), routine.id, 60)
    clock.set(WEDNESDAY)
    async with runtime.scope() as scope:
        await _bench_workout(scope.service(TrainingService), routine.id, 65)

    async with runtime.scope() as scope:
        review = await scope.service(InsightService).week_review()
        points = await scope.service(BodyService).trend()
        trend = {point.day: point.trend_kg for point in points}
        fat = {point.day: point.body_fat_trend_pct for point in points}
        budget = await scope.service(NutritionService).get_budget()

    assert (review.week_start, review.week_end, review.iso_week, review.days_elapsed) == (
        MONDAY,
        date(2013, 3, 10),
        10,
        3,
    )
    assert review.training is not None
    assert (review.training.workouts, review.training.planned) == (1, 2)
    chest = next(item for item in review.training.volume if item.group == bench.primary_group)
    assert (chest.sets, chest.status) == (3, "low")
    assert {item.kind for item in review.training.records} == {"estimated_1rm", "volume", "heaviest"}
    heaviest = next(item for item in review.training.records if item.kind == "heaviest")
    assert (heaviest.value, heaviest.previous, heaviest.day) == (65, 60, date(2013, 3, 6))
    [progress] = review.training.exercises
    assert (progress.exercise_id, progress.sessions, progress.trend) == (bench.id, 1, "up")

    assert review.nutrition is not None
    assert [day.day for day in review.nutrition.days] == [
        date(2013, 3, 4),
        date(2013, 3, 5),
        date(2013, 3, 6),
    ]
    assert review.nutrition.days_logged == 2
    assert review.nutrition.protein_goal_days == 1  # 5 kg skyr reach the goal, 50 g do not
    assert review.nutrition.budget.protein == budget.protein
    assert review.nutrition.avg_kcal == round(
        (review.nutrition.days[0].kcal + review.nutrition.days[2].kcal) / 2
    )

    assert review.weight is not None
    week = review.weight
    assert (week.start_day, week.end_day, week.measurements) == (date(2013, 2, 28), date(2013, 3, 5), 1)
    assert week.change_kg == round(trend[date(2013, 3, 5)] - trend[date(2013, 2, 28)], 2)
    assert week.previous_change_kg == round(trend[date(2013, 2, 28)] - trend[date(2013, 2, 25)], 2)
    assert review.body_fat is not None
    assert (review.body_fat.start_pct, review.body_fat.end_pct) == (
        fat[date(2013, 2, 28)],
        fat[date(2013, 3, 5)],
    )
    assert review.body_fat.change_pct is not None
    assert review.body_fat.change_pct < 0
    assessment = review.photo_assessment
    assert assessment is not None
    assert (assessment.day, assessment.body_fat_from_pct, assessment.body_fat_to_pct) == (
        date(2013, 3, 5),
        18,
        20,
    )
    assert (assessment.direction, assessment.recommendation) == ("same", "continue_cut")  # no earlier photo
    assert assessment.reason == "Bauch flacher als vor vier Wochen."

    async with runtime.scope() as scope:
        last_week = await scope.service(InsightService).week_review(date(2013, 3, 1))
        future = await scope.service(InsightService).week_review(date(2013, 3, 13))
        result = await get_week(scope, WeekArgs(week_start=date(2013, 3, 6)))
        scope.use_language("de")
        german = await get_week(scope, WeekArgs(week_start=date(2013, 3, 6)))

    assert last_week.week_start == date(2013, 2, 25)
    assert last_week.days_elapsed == 7
    assert last_week.training is not None
    assert last_week.training.workouts == 1
    assert last_week.training.records == []  # the first bench session ever is no record
    assert last_week.training.exercises[0].trend is None
    assert future.days_elapsed == 0
    assert future.nutrition is not None
    assert future.nutrition.days == []
    assert future.nutrition.avg_kcal is None
    assert future.body_fat is None  # no body fat value in that week
    assert future.photo_assessment == assessment  # the newest one up to the end of the week
    assert result.summary.startswith("Week 10 · 1/2 workouts · food logged on 2/3 days · Trend")
    assert german.summary.startswith("KW 10 · 1/2 Trainings · Essen an 2/3 Tagen erfasst · Trend")
    assert result.data is not None
    assert result.data["weekStart"] == "2013-03-04"


async def test_week_review_without_other_modules(
    make_settings: Callable[..., Settings], database_url: str
) -> None:
    specs = load_modules(["settings", "insights"])
    runtime = build_runtime(make_settings(database_url=database_url), specs, clock=FrozenClock(WEDNESDAY))
    try:
        async with runtime.scope() as scope:
            review = await scope.service(InsightService).week_review()
    finally:
        await runtime.aclose()
    assert review.week_start == MONDAY
    assert (review.training, review.nutrition, review.weight) == (None, None, None)
    assert (review.body_fat, review.photo_assessment) == (None, None)


async def test_api_week(client: AsyncClient) -> None:
    current = await client.get("/api/insights/week")
    assert current.status_code == 200
    start = date.fromisoformat(current.json()["weekStart"])
    assert start.weekday() == 0
    assert len(current.json()["training"]["volume"]) == 16
    past = await client.get("/api/insights/week", params={"start": "2013-03-06"})
    assert past.status_code == 200
    assert (past.json()["weekStart"], past.json()["weekEnd"]) == ("2013-03-04", "2013-03-10")
    assert (await client.get("/api/insights/week", params={"start": "kein-datum"})).status_code in (400, 422)
