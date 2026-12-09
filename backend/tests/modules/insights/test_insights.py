# SPDX-License-Identifier: AGPL-3.0-only

"""Insights aggregate training, nutrition and weight (the test database is shared: compare before/after)."""

from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from halewise.core.runtime import Runtime, Scope
from halewise.modules.body.ports import BodyService, WeightIn
from halewise.modules.exercises.ports import ExerciseService, body_region_label, muscle_group_label
from halewise.modules.exercises.seed import seed_exercises
from halewise.modules.foods.ports import FoodService
from halewise.modules.insights.ports import (
    InsightService,
    MacroBalance,
    RoutineRef,
    Today,
    WeekReview,
    WeekWeight,
    WorkoutRef,
)
from halewise.modules.insights.service import InsightServiceImpl, volume_status
from halewise.modules.insights.tools import week_summary
from halewise.modules.nutrition.ports import EntryIn, NutritionService
from halewise.modules.training.ports import (
    PlanIn,
    RoutineExerciseIn,
    RoutineIn,
    SetIn,
    SetUpdate,
    TrainingService,
    WorkoutStart,
    WorkoutUpdate,
)


def test_volume_traffic_light() -> None:
    assert volume_status(0) == "low"
    assert volume_status(9.5) == "low"
    assert volume_status(10) == "ok"
    assert volume_status(20) == "ok"
    assert volume_status(20.5) == "high"


async def test_dashboard_counts_done_sets_eaten_food_and_weight(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
        before = await scope.service(InsightService).dashboard()

    async with runtime.scope() as scope:
        bench = (await scope.service(ExerciseService).search("Bankdrücken", limit=1))[0]
        training = scope.service(TrainingService)
        plan = await training.create_plan(PlanIn(name="Insights-Test", active=True))
        routine = await training.create_routine(
            plan.id,
            RoutineIn(name="Brust A", exercises=[RoutineExerciseIn(exercise_id=bench.id, target_sets=3)]),
        )
        workout = await training.start_workout(WorkoutStart(routine_id=routine.id))
        for item in workout.exercises[0].sets:
            await training.update_set(item.id, SetUpdate(weight_kg=60, reps=8, done=True))
        await training.finish_workout(workout.id)
        skyr = (await scope.service(FoodService).search("Skyr"))[0]
        await scope.service(NutritionService).add_entry(EntryIn(food_id=skyr.id, amount_g=200))
        await scope.service(BodyService).add_weight(WeightIn(weight_kg=81.0))

    async with runtime.scope() as scope:
        after = await scope.service(InsightService).dashboard()
        summary = await scope.service(InsightService).context_summary()

    chest_before = next(item.sets for item in before.volume if item.group == bench.primary_group)
    chest_after = next(item.sets for item in after.volume if item.group == bench.primary_group)
    assert chest_after - chest_before == 3
    for group in bench.secondary_groups:
        delta = next(item.sets for item in after.volume if item.group == group) - next(
            item.sets for item in before.volume if item.group == group
        )
        assert delta == 1.5
    assert after.workouts_week == before.workouts_week + 1
    assert after.today.kcal.eaten > before.today.kcal.eaten
    assert after.nutrition[-1].day == after.today.day
    assert after.today.trend_kg is not None
    assert after.today.last_workout is not None
    assert after.today.next_routine is not None
    assert after.today.next_routine.plan_name == "Insights-Test"
    assert "Eaten today" in summary
    assert "Trend weight" in summary


def _today() -> Today:
    return Today(
        day=date(2026, 11, 13),
        kcal=MacroBalance(eaten=1234.4, budget=2500),
        protein=MacroBalance(eaten=80, budget=160),
        carbs=MacroBalance(eaten=150, budget=250),
        fat=MacroBalance(eaten=40, budget=80),
        next_routine=RoutineRef(id="r", name="Push A", plan_name="PPL"),
        open_workout=WorkoutRef(id="o", name="Pull B", day=date(2026, 11, 13)),
        last_workout=WorkoutRef(id="l", name="Legs", day=date(2026, 11, 11)),
        trend_kg=82.44,
        trend_change_week_kg=-0.36,
    )


async def test_context_summary_in_english(db_scope: Scope, monkeypatch: pytest.MonkeyPatch) -> None:
    service = InsightServiceImpl(db_scope)

    async def today() -> Today:
        return _today()

    monkeypatch.setattr(service, "today", today)
    assert await service.context_summary() == "\n".join(
        [
            "Eaten today: 1234 of 2500 kcal, protein 80/160 g, carbs 150/250 g, fat 40/80 g.",
            "Open workout: Pull B (since 2026-11-13).",
            'Next routine from plan "PPL": Push A.',
            "Last workout: Legs on 2026-11-11.",
            "Trend weight: 82.4 kg, -0.4 kg in 7 days.",
        ]
    )


async def test_context_summary_in_german(db_scope: Scope, monkeypatch: pytest.MonkeyPatch) -> None:
    db_scope.use_language("de")
    service = InsightServiceImpl(db_scope)

    async def today() -> Today:
        return _today().model_copy(
            update={
                "next_routine": RoutineRef(id="r", name="Push A"),
                "open_workout": None,
                "trend_change_week_kg": 0.5,
            }
        )

    monkeypatch.setattr(service, "today", today)
    assert await service.context_summary() == "\n".join(
        [
            "Heute gegessen: 1234 von 2500 kcal, Protein 80/160 g, KH 150/250 g, Fett 40/80 g.",
            "Nächste Routine: Push A.",
            "Letztes Training: Legs am 11.11..",
            "Trendgewicht: 82,4 kg, +0,5 kg in 7 Tagen.",
        ]
    )


def test_week_summary_in_both_languages() -> None:
    review = WeekReview(
        week_start=date(2026, 11, 9),
        week_end=date(2026, 11, 15),
        iso_week=46,
        days_elapsed=5,
        weight=WeekWeight(measurements=3, change_kg=-0.42),
    )
    assert week_summary(review, "en") == "Week 46 · Trend -0.4 kg"
    assert week_summary(review, "de") == "KW 46 · Trend -0,4 kg"


async def test_api_today_and_dashboard(client: AsyncClient) -> None:
    today = await client.get("/api/insights/today")
    assert today.status_code == 200
    assert "kcal" in today.json()
    dashboard = await client.get("/api/insights/dashboard")
    assert dashboard.status_code == 200
    assert len(dashboard.json()["volume"]) == 16
    side = next(item for item in dashboard.json()["volume"] if item["group"] == "side_delts")
    assert (side["region"], side["regionLabel"], side["minSets"], side["maxSets"]) == (
        "shoulders",
        body_region_label("shoulders", "en"),
        10,
        20,
    )
    assert side["label"] == muscle_group_label("side_delts", "en")
    nutrition = dashboard.json()["nutrition"]
    assert 1 <= len(nutrition) <= 7  # this week, Monday to today
    assert date.fromisoformat(nutrition[0]["day"]).weekday() == 0


@pytest.mark.usefixtures("german")
async def test_api_dashboard_labels_in_german(client: AsyncClient) -> None:
    dashboard = await client.get("/api/insights/dashboard")
    side = next(item for item in dashboard.json()["volume"] if item["group"] == "side_delts")
    assert (side["label"], side["regionLabel"]) == (
        muscle_group_label("side_delts", "de"),
        body_region_label("shoulders", "de"),
    )


async def test_sets_at_zero_kg_count_only_for_bodyweight_exercises(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
        before = await scope.service(InsightService).dashboard()
        exercises = scope.service(ExerciseService)
        leg_press = next(
            item for item in await exercises.search("Beinpresse", limit=5) if item.slug == "beinpresse"
        )
        crunches = next(
            item
            for item in await exercises.search("Reverse Crunches", limit=5)
            if item.slug == "reverse-crunches"
        )
        training = scope.service(TrainingService)
        workout = await training.start_workout(WorkoutStart(free=True))
        await training.add_set(workout.id, SetIn(exercise_id=leg_press.id, weight_kg=0, reps=10))
        await training.add_set(workout.id, SetIn(exercise_id=crunches.id, weight_kg=0, reps=15))
        await training.finish_workout(workout.id)

    async with runtime.scope() as scope:
        after = await scope.service(InsightService).dashboard()

    def delta(group: str) -> float:
        return next(item.sets for item in after.volume if item.group == group) - next(
            item.sets for item in before.volume if item.group == group
        )

    assert delta("quads") == 0  # the machine at 0 kg: nothing moved
    assert delta("abs") == 1  # bodyweight exercise counts without weight


async def test_volume_counts_the_current_week_from_monday(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
        before = await scope.service(InsightService).dashboard()
        exercises = scope.service(ExerciseService)
        curl = next(item for item in await exercises.search("SZ-Curls", limit=5) if item.slug == "sz-curls")
        training = scope.service(TrainingService)
        workout = await training.start_workout(WorkoutStart(free=True))
        await training.add_set(workout.id, SetIn(exercise_id=curl.id, weight_kg=30, reps=10))
        last_sunday = scope.today() - timedelta(days=scope.today().weekday() + 1)
        await training.update_workout(workout.id, WorkoutUpdate(day=last_sunday))
        await training.finish_workout(workout.id)

    async with runtime.scope() as scope:
        after = await scope.service(InsightService).dashboard()

    biceps = [
        next(item.sets for item in result.volume if item.group == "biceps") for result in (before, after)
    ]
    assert biceps[0] == biceps[1]  # last week's Sunday does not count for this week
