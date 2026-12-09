# SPDX-License-Identifier: AGPL-3.0-only

import uuid
from datetime import timedelta

import pytest

from halewise.contracts.events import WorkoutDeleted, WorkoutFinished, WorkoutUpdated
from halewise.core.errors import NotFoundError
from halewise.core.runtime import Runtime
from halewise.modules.exercises.ports import Exercise, ExerciseIn, ExerciseService
from halewise.modules.training.ports import (
    FREE_WORKOUT_TEXT,
    PlanIn,
    RoutineExerciseIn,
    RoutineExerciseUpdate,
    RoutineIn,
    SetIn,
    SetUpdate,
    TrainingService,
    WorkoutStart,
    WorkoutUpdate,
)


async def custom_exercise(runtime: Runtime, name: str) -> Exercise:
    """A fresh exercise, so no other test's history leaks into the prefill."""
    async with runtime.scope() as scope:
        return await scope.service(ExerciseService).create(
            ExerciseIn(name=f"{name} {uuid.uuid4().hex[:6]}", primary_group="back")
        )


async def test_workout_is_prefilled_from_the_last_time(seeded: Runtime) -> None:
    row = await custom_exercise(seeded, "Rudern")
    pull = await custom_exercise(seeded, "Zug")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name="Prefill", active=True))
        routine = await service.create_routine(
            plan.id,
            RoutineIn(
                name="Rücken",
                exercises=[
                    RoutineExerciseIn(exercise_id=row.id, target_sets=3, rep_min=8, rep_max=12, rest_s=120),
                    RoutineExerciseIn(exercise_id=pull.id, target_sets=2, rep_min=10, rep_max=15),
                ],
            ),
        )
        first = await service.start_workout(WorkoutStart())
    # without history: target sets × rep_min at 0 kg
    assert first.routine_id == routine.id
    assert first.name == "Rücken"
    assert [(s.weight_kg, s.reps, s.done) for s in first.exercises[0].sets] == [(0.0, 8, False)] * 3
    assert [(s.weight_kg, s.reps) for s in first.exercises[1].sets] == [(0.0, 10)] * 2
    assert first.exercises[0].last is None
    assert first.exercises[0].rest_s == 120

    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        for set_, reps in zip(first.exercises[0].sets, (8, 8, 6), strict=True):
            await service.update_set(set_.id, SetUpdate(weight_kg=60, reps=reps, done=True))
        warmup = await service.add_set(
            first.id, SetIn(exercise_id=row.id, weight_kg=20, reps=12, done=True, warmup=True)
        )
        assert warmup.set_index == 3
        # the second exercise is never ticked off: finishing counts its sets anyway
    async with seeded.events.listen() as queue:
        async with seeded.scope() as scope:
            finished = await scope.service(TrainingService).finish_workout(first.id)
        event = queue.get_nowait()
    assert event == WorkoutFinished(workout_id=first.id, day=finished.day)
    assert finished.finished_at is not None

    async with seeded.scope() as scope:
        second = await scope.service(TrainingService).start_workout(WorkoutStart(routine_id=routine.id))
    rowing = second.exercises[0]
    assert [(s.weight_kg, s.reps, s.warmup, s.done) for s in rowing.sets] == [
        (60.0, 8, False, False),
        (60.0, 8, False, False),
        (60.0, 6, False, False),
        (20.0, 12, True, False),
    ]
    assert rowing.last is not None
    assert rowing.last.summary == "8/8/6 @ 60 kg"
    assert rowing.last.workout_id == first.id
    assert second.exercises[1].last is not None
    assert second.exercises[1].last.summary == "2×10"
    assert [(s.weight_kg, s.reps) for s in second.exercises[1].sets] == [(0.0, 10)] * 2

    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        listed = await service.list_workouts(limit=10)
        again = await service.finish_workout(first.id)  # already finished: unchanged
    summary = next(item for item in listed if item.id == first.id)
    assert (summary.exercise_count, summary.done_sets) == (2, 5)
    assert again.finished_at == finished.finished_at


async def test_free_workout_sets_and_editing(seeded: Runtime) -> None:
    curl = await custom_exercise(seeded, "Curl")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        workout = await service.start_workout(WorkoutStart(free=True))
        assert workout.name == FREE_WORKOUT_TEXT.en == "Free workout"
        assert workout.exercises == []
        first = await service.add_set(workout.id, SetIn(exercise_id=curl.id, weight_kg=12.5, reps=10))
        second = await service.add_set(workout.id, SetIn(exercise_id=curl.id))
        assert (second.weight_kg, second.reps, second.set_index) == (12.5, 10, 1)
        await service.delete_set(first.id)
        edited = await service.update_workout(workout.id, WorkoutUpdate(name="Arme", note="kurz"))
        assert edited.name == "Arme"
        assert [s.id for s in edited.exercises[0].sets] == [second.id]
        await service.delete_workout(workout.id)
        with pytest.raises(NotFoundError):
            await service.get_workout(workout.id)


async def test_finishing_counts_every_set_with_repetitions(seeded: Runtime) -> None:
    press = await custom_exercise(seeded, "Drücken")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        workout = await service.start_workout(WorkoutStart(free=True))
        await service.add_set(workout.id, SetIn(exercise_id=press.id, weight_kg=20, reps=12, warmup=True))
        await service.add_set(workout.id, SetIn(exercise_id=press.id, weight_kg=60, reps=8))
        await service.add_set(workout.id, SetIn(exercise_id=press.id, weight_kg=60, reps=0))
        finished = await service.finish_workout(workout.id)
        listed = await service.list_workouts(limit=50)
    assert [(s.reps, s.warmup, s.done) for s in finished.exercises[0].sets] == [
        (12, True, True),
        (8, False, True),
        (0, False, False),
    ]
    assert next(item for item in listed if item.id == workout.id).done_sets == 1

    async with seeded.scope() as scope:
        again = await scope.service(TrainingService).add_set(
            (await scope.service(TrainingService).start_workout(WorkoutStart(free=True))).id,
            SetIn(exercise_id=press.id),
        )
    assert (again.weight_kg, again.reps) == (60.0, 8)  # prefilled from the finished workout


async def test_workout_of_an_earlier_day_is_finished_automatically(seeded: Runtime) -> None:
    squat = await custom_exercise(seeded, "Kniebeuge")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        workout = await service.start_workout(WorkoutStart(free=True))
        await service.add_set(workout.id, SetIn(exercise_id=squat.id, weight_kg=80, reps=10))
        yesterday = scope.today() - timedelta(days=1)
        await service.update_workout(workout.id, WorkoutUpdate(day=yesterday))
    async with seeded.events.listen() as queue:
        async with seeded.scope() as scope:
            service = scope.service(TrainingService)
            current = await service.open_workout()
            stale = await service.get_workout(workout.id)
        events = [queue.get_nowait() for _ in range(queue.qsize())]
    assert current is None or current.id != workout.id
    assert stale.finished_at is not None
    assert [s.done for s in stale.exercises[0].sets] == [True]
    assert WorkoutFinished(workout_id=workout.id, day=yesterday) in events


async def test_changing_or_deleting_a_finished_workout_publishes_events(seeded: Runtime) -> None:
    dip = await custom_exercise(seeded, "Dips")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        workout = await service.start_workout(WorkoutStart(free=True))
        first = await service.add_set(workout.id, SetIn(exercise_id=dip.id, reps=10))
    async with seeded.events.listen() as queue:
        async with seeded.scope() as scope:
            await scope.service(TrainingService).update_set(
                first.id, SetUpdate(reps=11)
            )  # still open: no event
        assert queue.empty()
        async with seeded.scope() as scope:
            service = scope.service(TrainingService)
            finished = await service.finish_workout(workout.id)
            await service.update_set(first.id, SetUpdate(reps=12))
            extra = await service.add_set(workout.id, SetIn(exercise_id=dip.id, reps=8))
            await service.delete_set(extra.id)
            await service.delete_workout(workout.id)
        events = [queue.get_nowait() for _ in range(queue.qsize())]
    updated = WorkoutUpdated(workout_id=workout.id, day=finished.day)
    assert events == [
        WorkoutFinished(workout_id=workout.id, day=finished.day),
        updated,
        updated,
        updated,
        WorkoutDeleted(workout_id=workout.id, day=finished.day),
    ]


async def test_progression_shows_trend_and_double_progression(seeded: Runtime) -> None:
    press = await custom_exercise(seeded, "Schulterdrücken")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name="Progression"))
        routine = await service.create_routine(
            plan.id,
            RoutineIn(
                name="Schulter",
                exercises=[RoutineExerciseIn(exercise_id=press.id, target_sets=2, rep_min=8, rep_max=10)],
            ),
        )
        assert routine.exercises[0].weight_step_kg == 2.5
        assert routine.exercises[0].progression is None  # never trained

    async def train(weight: float, reps: int) -> None:
        async with seeded.scope() as scope:
            service = scope.service(TrainingService)
            workout = await service.start_workout(WorkoutStart(routine_id=routine.id))
            for item in workout.exercises[0].sets:
                await service.update_set(item.id, SetUpdate(weight_kg=weight, reps=reps))
            await service.finish_workout(workout.id)

    await train(40, 8)
    await train(40, 10)  # all sets at the top of the range
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        current = (await service.get_routine(routine.id)).exercises[0]
        changed = await service.update_routine_exercise(
            current.id, RoutineExerciseUpdate(weight_step_kg=1.25)
        )
        workout = await service.start_workout(WorkoutStart(routine_id=routine.id))
    assert current.progression is not None
    assert current.progression.trend == "up"
    assert current.progression.suggested_weight_kg == 42.5
    assert current.progression.estimated_1rm_kg == round(40 * (1 + 10 / 30), 1)
    assert changed.weight_step_kg == 1.25
    assert changed.progression is not None
    assert changed.progression.suggested_weight_kg == 41.25
    progression = workout.exercises[0].progression
    assert progression is not None
    assert (progression.trend, progression.suggested_weight_kg) == ("up", 41.25)
