# SPDX-License-Identifier: AGPL-3.0-only

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import update

from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.runtime import Runtime
from halewise.modules.exercises.ports import Exercise, ExerciseIn, ExerciseService
from halewise.modules.training.models import TrainingRoutineExercise, TrainingWorkout
from halewise.modules.training.ports import (
    DELETED_EXERCISE_TEXT,
    PlanIn,
    PlanUpdate,
    RoutineExerciseIn,
    RoutineExerciseUpdate,
    RoutineIn,
    SetUpdate,
    TrainingService,
    WorkoutStart,
)

type FindExercise = Callable[[str], Awaitable[Exercise]]


async def test_exactly_one_plan_is_active(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        first = await service.create_plan(PlanIn(name="Ganzkörper", active=True))
        second = await service.create_plan(PlanIn(name="4er-Split", active=True))
        third = await service.create_plan(PlanIn(name="Urlaub"))
    assert second.active
    assert not third.active  # a plan is active already

    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        active = await service.active_plan()
        assert active is not None
        assert active.id == second.id
        assert not (await service.get_plan(first.id)).active
        switched = await service.update_plan(first.id, PlanUpdate(active=True, note="Zurück zur Basis"))
        assert switched.active
        assert switched.note == "Zurück zur Basis"
        assert not (await service.get_plan(second.id)).active
        plans = await service.list_plans()
    assert plans[0].id == first.id
    assert sum(plan.active for plan in plans) == 1


async def test_routines_with_exercises_and_order(seeded: Runtime, find_exercise: FindExercise) -> None:
    bench = await find_exercise("Bench Press")
    row = await find_exercise("Seated Cable Row")
    curls = await find_exercise("Dumbbell Curl")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name="OK/UK"))
        upper = await service.create_routine(
            plan.id,
            RoutineIn(
                name="  Oberkörper   A ",
                exercises=[
                    RoutineExerciseIn(exercise_id=bench.id, target_sets=4, rep_min=6, rep_max=8, rest_s=180),
                    RoutineExerciseIn(exercise_id=row.id),
                ],
            ),
        )
        lower = await service.create_routine(plan.id, RoutineIn(name="Unterkörper A"))
        added = await service.add_routine_exercise(
            upper.id, RoutineExerciseIn(exercise_id=curls.id, superset=1)
        )
    assert upper.name == "Oberkörper A"
    assert [item.exercise_name for item in upper.exercises] == ["Bench Press", "Seated Cable Row"]
    assert upper.exercises[0].rest_s == 180
    assert upper.exercises[0].primary_group == "chest"
    assert added.position == 2
    assert lower.position == 1

    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        reordered = await service.reorder_routine_exercises(
            upper.id, [added.id, upper.exercises[0].id, upper.exercises[1].id]
        )
        plan_after = await service.reorder_routines(plan.id, [lower.id, upper.id])
        updated = await service.update_routine_exercise(
            added.id, RoutineExerciseUpdate(rep_min=10, rep_max=15, superset=None)
        )
    assert [item.id for item in reordered.exercises] == [
        added.id,
        upper.exercises[0].id,
        upper.exercises[1].id,
    ]
    assert [routine.name for routine in plan_after.routines] == ["Unterkörper A", "Oberkörper A"]
    assert (updated.rep_min, updated.rep_max, updated.superset) == (10, 15, None)

    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        with pytest.raises(ValidationFailedError):
            await service.reorder_routines(plan.id, [upper.id])
        await service.remove_routine_exercise(added.id)
        assert len((await service.get_routine(upper.id)).exercises) == 2
        await service.delete_plan(plan.id)
        with pytest.raises(NotFoundError):
            await service.get_routine(upper.id)


async def test_rep_range_stays_valid(seeded: Runtime, find_exercise: FindExercise) -> None:
    bench = await find_exercise("Bench Press")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name="Range"))
        routine = await service.create_routine(plan.id, RoutineIn(name="A"))
        item = await service.add_routine_exercise(
            routine.id, RoutineExerciseIn(exercise_id=bench.id, rep_min=8, rep_max=12)
        )
        raised = await service.update_routine_exercise(item.id, RoutineExerciseUpdate(rep_min=15))
        assert (raised.rep_min, raised.rep_max) == (15, 15)
        with pytest.raises(ValidationFailedError):
            await service.update_routine_exercise(item.id, RoutineExerciseUpdate(rep_min=10, rep_max=5))


async def test_unknown_exercise_cannot_be_added(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name="X"))
        routine = await service.create_routine(plan.id, RoutineIn(name="A"))
        with pytest.raises(NotFoundError):
            await service.add_routine_exercise(
                routine.id, RoutineExerciseIn(exercise_id="0198a6f0-0000-7000-8000-000000000001")
            )


async def test_next_routine_rotates_after_the_last_finished_workout(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name="Rotation"))
        names = ["Oberkörper A", "Unterkörper A", "Oberkörper B"]
        routines = [await service.create_routine(plan.id, RoutineIn(name=name)) for name in names]
        assert (await service.get_plan(plan.id)).next_routine_id == routines[0].id

    async def train(routine_index: int, finished_hour: int | None) -> None:
        async with seeded.scope() as scope:
            scope.session.add(
                TrainingWorkout(
                    routine_id=routines[routine_index].id,
                    plan_id=plan.id,
                    name=names[routine_index],
                    day=date(2026, 3, 2),
                    started_at=datetime(2026, 3, 2, 6, tzinfo=UTC),
                    finished_at=None
                    if finished_hour is None
                    else datetime(2026, 3, 2, finished_hour, tzinfo=UTC),
                )
            )

    await train(1, finished_hour=8)
    await train(0, finished_hour=7)  # finished earlier: does not count as the last one
    await train(2, finished_hour=None)  # still open: does not count
    async with seeded.scope() as scope:
        nxt = await scope.service(TrainingService).next_routine(plan.id)
    assert nxt is not None
    assert nxt.name == "Oberkörper B"

    await train(2, finished_hour=9)
    async with seeded.scope() as scope:
        nxt = await scope.service(TrainingService).next_routine(plan.id)
    assert nxt is not None
    assert nxt.name == "Oberkörper A"


async def test_deleted_exercise_leaves_the_routines(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        custom = await scope.service(ExerciseService).create(
            ExerciseIn(name=f"Landmine Row {uuid.uuid4().hex[:6]}", primary_group="back")
        )
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name="Events"))
        routine = await service.create_routine(
            plan.id, RoutineIn(name="Rücken", exercises=[RoutineExerciseIn(exercise_id=custom.id)])
        )
        recent = await service.recent_exercise_ids(5)
    assert routine.exercises[0].exercise_name == custom.name
    assert custom.id in recent

    async with seeded.scope() as scope:
        await scope.service(ExerciseService).delete(custom.id)
    # the subscription ran after the commit
    async with seeded.scope() as scope:
        assert (await scope.service(TrainingService).get_routine(routine.id)).exercises == []


async def test_routine_shows_exercises_missing_from_the_library(
    seeded: Runtime, find_exercise: FindExercise
) -> None:
    bench = await find_exercise("Bench Press")
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name="Missing"))
        routine = await service.create_routine(
            plan.id, RoutineIn(name="A", exercises=[RoutineExerciseIn(exercise_id=bench.id)])
        )
        # simulate an exercise that vanished without the event (e.g. a restored backup)
        await scope.session.execute(
            update(TrainingRoutineExercise)
            .where(TrainingRoutineExercise.id == routine.exercises[0].id)
            .values(exercise_id=str(uuid.uuid4()))
        )
        reloaded = await service.get_routine(routine.id)
        scope.use_language("de")
        german = await service.get_routine(routine.id)
    assert reloaded.exercises[0].exercise_name == DELETED_EXERCISE_TEXT.en == "Deleted exercise"
    assert german.exercises[0].exercise_name == "Gelöschte Übung"
    assert reloaded.exercises[0].primary_group is None


async def test_volume_per_week_and_per_session(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        exercises = scope.service(ExerciseService)
        chest = await exercises.create(
            ExerciseIn(
                name=f"Drücken {uuid.uuid4().hex[:6]}", primary_group="chest", secondary_groups=["triceps"]
            )
        )
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name=f"Volumen {uuid.uuid4().hex[:6]}"))
        upper = await service.create_routine(
            plan.id, RoutineIn(name="A", exercises=[RoutineExerciseIn(exercise_id=chest.id, target_sets=12)])
        )
        await service.create_routine(
            plan.id, RoutineIn(name="B", exercises=[RoutineExerciseIn(exercise_id=chest.id, target_sets=10)])
        )
        week = await service.plan_volume(plan.id)
        session = await service.routine_volume(upper.id)
    assert week is not None
    assert (week.per, week.min_sets, week.max_sets) == ("week", 10, 20)
    planned = [(item.group, item.sets, item.rating) for item in week.groups if item.sets > 0]
    assert planned == [("chest", 22.0, "high"), ("triceps", 11.0, "optimal")]
    assert all(item.done_sets is not None for item in week.groups)
    assert session.per == "session"
    assert [(item.group, item.sets, item.rating) for item in session.groups] == [
        ("chest", 12.0, "high"),
        ("triceps", 6.0, "optimal"),
    ]


async def test_weekly_plan_volume_shows_the_sets_done_this_week(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        exercises = scope.service(ExerciseService)
        calf = await exercises.create(
            ExerciseIn(name=f"Wade {uuid.uuid4().hex[:6]}", primary_group="calves", equipment="machine")
        )
        service = scope.service(TrainingService)
        plan = await service.create_plan(PlanIn(name=f"Gemacht {uuid.uuid4().hex[:6]}", active=True))
        routine = await service.create_routine(
            plan.id,
            RoutineIn(name="Waden", exercises=[RoutineExerciseIn(exercise_id=calf.id, target_sets=4)]),
        )
        before = await service.plan_volume(plan.id)
        workout = await service.start_workout(WorkoutStart(routine_id=routine.id))
        for item in workout.exercises[0].sets[:3]:
            await service.update_set(item.id, SetUpdate(weight_kg=80, reps=15))
        await service.delete_set(workout.exercises[0].sets[3].id)
        await service.finish_workout(workout.id)
        after = await service.plan_volume(plan.id)
    assert before is not None
    assert after is not None
    calves_before = next(item for item in before.groups if item.group == "calves")
    calves_after = next(item for item in after.groups if item.group == "calves")
    assert calves_after.sets == 4  # planned
    assert calves_after.done_sets == (calves_before.done_sets or 0) + 3
    # the plan (4 sets) and the done sets each get their own rating against the limits of the group
    assert calves_after.rating == "low"
    done = calves_after.done_sets or 0
    assert calves_after.done_rating == ("low" if done < 10 else "optimal" if done <= 20 else "high")
