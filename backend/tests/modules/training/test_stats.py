# SPDX-License-Identifier: AGPL-3.0-only

import uuid
from datetime import date, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from halewise.core.runtime import Runtime
from halewise.modules.exercises.ports import ExerciseIn, ExerciseService
from halewise.modules.training.ports import SetIn, TrainingService, WorkoutStart, WorkoutUpdate
from halewise.modules.training.prefill import SetPlan
from halewise.modules.training.stats import session_point, tonnage, week_start, week_starts


def test_session_point_uses_the_heaviest_working_set() -> None:
    point = session_point([SetPlan(20, 12, warmup=True), SetPlan(60, 8), SetPlan(60, 10), SetPlan(55, 12)])
    assert point is not None
    assert (point.best_weight_kg, point.best_reps) == (60, 10)
    assert point.estimated_1rm_kg == round(60 * (1 + 10 / 30), 1)
    assert point.volume_kg == 60 * 8 + 60 * 10 + 55 * 12
    assert session_point([SetPlan(20, 12, warmup=True)]) is None
    assert tonnage([SetPlan(20, 12, warmup=True), SetPlan(50, 10)]) == 500


@settings(deadline=None)  # a slow first example must not fail the test
@given(st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 1, 1)))
def test_week_start_is_the_monday_before(day: date) -> None:
    start = week_start(day)
    assert start.weekday() == 0
    assert 0 <= (day - start).days < 7


def test_week_starts_end_with_the_current_week() -> None:
    assert week_starts(date(2026, 11, 4), 3) == [date(2026, 10, 19), date(2026, 10, 26), date(2026, 11, 2)]


async def test_exercise_history_records_and_weekly_totals(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        curl = await scope.service(ExerciseService).create(
            ExerciseIn(
                name=f"Statistik-Curl {uuid.uuid4().hex[:6]}",
                primary_group="biceps",
                secondary_groups=["forearms"],
            )
        )
        today = scope.today()

    async def train(day: date, *sets: tuple[float, int]) -> str:
        async with seeded.scope() as scope:
            service = scope.service(TrainingService)
            workout = await service.start_workout(WorkoutStart(free=True))
            for weight, reps in sets:
                await service.add_set(workout.id, SetIn(exercise_id=curl.id, weight_kg=weight, reps=reps))
            await service.update_workout(workout.id, WorkoutUpdate(day=day))
            await service.finish_workout(workout.id)
            return workout.id

    last_week = week_start(today) - timedelta(days=3)
    first = await train(last_week, (12.5, 10), (12.5, 8))
    second = await train(today, (15, 8), (15, 8), (15, 6))

    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        stats = await service.exercise_stats(curl.id)
        trained = await service.trained_exercises()
        weeks = await service.weekly_stats(2)

    assert [point.workout_id for point in stats.points] == [first, second]
    assert stats.heaviest is not None
    assert (stats.heaviest.value, stats.heaviest.workout_id) == (15, second)
    assert stats.best_volume is not None
    assert stats.best_volume.value == 15 * 22
    assert stats.best_1rm is not None
    assert stats.best_1rm.value == round(15 * (1 + 8 / 30), 1)
    assert next(item for item in trained if item.exercise_id == curl.id).sessions == 2

    assert [week.week_start for week in weeks] == [week_start(last_week), week_start(today)]
    current = weeks[1]
    biceps = next(item for item in current.groups if item.group == "biceps")
    forearms = next(item for item in current.groups if item.group == "forearms")
    assert biceps.sets >= 3
    assert forearms.sets >= 1.5
    assert current.tonnage_kg >= 15 * 22
