# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``training`` module (mounted at ``/api``)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.modules.training.ports import (
    ExerciseStats,
    Plan,
    PlanIn,
    PlanUpdate,
    Reorder,
    Routine,
    RoutineExercise,
    RoutineExerciseIn,
    RoutineExerciseUpdate,
    RoutineIn,
    RoutineUpdate,
    SetIn,
    SetUpdate,
    TrainedExercise,
    TrainingService,
    VolumeAnalysis,
    WeekStats,
    Workout,
    WorkoutSet,
    WorkoutStart,
    WorkoutSummary,
    WorkoutUpdate,
)

router = APIRouter(
    prefix="/training",
    tags=["training"],
    generate_unique_id_function=operation_id,
    responses=PROBLEM_RESPONSES,
)


def get_service(scope: ScopeDep) -> TrainingService:
    """Return the training service of the request's scope."""
    return scope.service(TrainingService)


ServiceDep = Annotated[TrainingService, Depends(get_service)]


# Plans ----------------------------------------------------------------------------------------------
@router.get("/plans")
async def list_plans(service: ServiceDep) -> list[Plan]:
    """List all plans with their routines (the active plan first)."""
    return await service.list_plans()


@router.get("/plans/active")
async def get_active_plan(service: ServiceDep) -> Plan | None:
    """The active plan with its routines and the routine to train next (``null`` without a plan)."""
    return await service.active_plan()


@router.post("/plans", status_code=status.HTTP_201_CREATED)
async def create_plan(service: ServiceDep, data: PlanIn) -> Plan:
    """Create a plan (the first plan becomes active)."""
    return await service.create_plan(data)


@router.get("/plans/{plan_id}")
async def get_plan(service: ServiceDep, plan_id: str) -> Plan:
    """Get one plan with its routines."""
    return await service.get_plan(plan_id)


@router.patch("/plans/{plan_id}")
async def update_plan(service: ServiceDep, plan_id: str, data: PlanUpdate) -> Plan:
    """Rename a plan, change its note or make it the active plan."""
    return await service.update_plan(plan_id, data)


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_plan(service: ServiceDep, plan_id: str) -> None:
    """Delete a plan and its routines (logged workouts stay)."""
    await service.delete_plan(plan_id)


@router.get("/plans/{plan_id}/volume")
async def get_plan_volume(service: ServiceDep, plan_id: str) -> VolumeAnalysis | None:
    """Planned working sets and tonnage per muscle group and week, with traffic light (10–20 sets optimal)."""
    return await service.plan_volume(plan_id)


@router.put("/plans/{plan_id}/routine-order")
async def reorder_routines(service: ServiceDep, plan_id: str, data: Reorder) -> Plan:
    """Put the routines of a plan in a new order."""
    return await service.reorder_routines(plan_id, data.ids)


@router.post("/plans/{plan_id}/routines", status_code=status.HTTP_201_CREATED)
async def create_routine(service: ServiceDep, plan_id: str, data: RoutineIn) -> Routine:
    """Append a routine to a plan."""
    return await service.create_routine(plan_id, data)


# Routines -------------------------------------------------------------------------------------------
@router.get("/routines/{routine_id}")
async def get_routine(service: ServiceDep, routine_id: str) -> Routine:
    """Get one routine with its exercises."""
    return await service.get_routine(routine_id)


@router.get("/routines/{routine_id}/volume")
async def get_routine_volume(service: ServiceDep, routine_id: str) -> VolumeAnalysis:
    """Planned working sets and tonnage per muscle group in one session (more than 10 sets is too much)."""
    return await service.routine_volume(routine_id)


@router.patch("/routines/{routine_id}")
async def update_routine(service: ServiceDep, routine_id: str, data: RoutineUpdate) -> Routine:
    """Rename a routine."""
    return await service.update_routine(routine_id, data)


@router.delete("/routines/{routine_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_routine(service: ServiceDep, routine_id: str) -> None:
    """Delete a routine (logged workouts stay)."""
    await service.delete_routine(routine_id)


@router.put("/routines/{routine_id}/exercise-order")
async def reorder_routine_exercises(service: ServiceDep, routine_id: str, data: Reorder) -> Routine:
    """Put the exercises of a routine in a new order."""
    return await service.reorder_routine_exercises(routine_id, data.ids)


@router.post("/routines/{routine_id}/exercises", status_code=status.HTTP_201_CREATED)
async def add_routine_exercise(
    service: ServiceDep, routine_id: str, data: RoutineExerciseIn
) -> RoutineExercise:
    """Append an exercise to a routine."""
    return await service.add_routine_exercise(routine_id, data)


@router.patch("/routine-exercises/{routine_exercise_id}")
async def update_routine_exercise(
    service: ServiceDep, routine_exercise_id: str, data: RoutineExerciseUpdate
) -> RoutineExercise:
    """Change sets, repetition range, RIR, rest or superset of a routine exercise."""
    return await service.update_routine_exercise(routine_exercise_id, data)


@router.delete("/routine-exercises/{routine_exercise_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_routine_exercise(service: ServiceDep, routine_exercise_id: str) -> None:
    """Remove an exercise from its routine."""
    await service.remove_routine_exercise(routine_exercise_id)


# History --------------------------------------------------------------------------------------------
@router.get("/recent-exercises")
async def recent_exercises(service: ServiceDep, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[str]:
    """IDs of the exercises used most recently, newest first (for "zuletzt benutzt" in the picker)."""
    return await service.recent_exercise_ids(limit)


# Statistics -----------------------------------------------------------------------------------------
@router.get("/stats/exercises")
async def list_trained_exercises(service: ServiceDep) -> list[TrainedExercise]:
    """Exercises with counted sets, most recently trained first."""
    return await service.trained_exercises()


@router.get("/stats/exercises/{exercise_id}")
async def get_exercise_stats(service: ServiceDep, exercise_id: str) -> ExerciseStats:
    """History (best set, estimated 1RM, volume per workout) and personal records of an exercise."""
    return await service.exercise_stats(exercise_id)


@router.get("/stats/weekly")
async def get_weekly_stats(
    service: ServiceDep, weeks: Annotated[int, Query(ge=1, le=104)] = 12
) -> list[WeekStats]:
    """Moved load, workouts and sets per muscle group per week (Monday to Sunday), oldest first."""
    return await service.weekly_stats(weeks)


# Workouts -------------------------------------------------------------------------------------------
@router.post("/workouts", status_code=status.HTTP_201_CREATED)
async def start_workout(service: ServiceDep, data: WorkoutStart) -> Workout:
    """Start a workout (default: the next routine of the active plan), prefilled from the last time."""
    return await service.start_workout(data)


@router.get("/workouts")
async def list_workouts(
    service: ServiceDep,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[WorkoutSummary]:
    """List workouts, newest first."""
    return await service.list_workouts(start, end, limit)


@router.get("/workouts/open")
async def get_open_workout(service: ServiceDep) -> Workout | None:
    """The workout in progress (``null`` if none)."""
    return await service.open_workout()


@router.get("/workouts/{workout_id}")
async def get_workout(service: ServiceDep, workout_id: str) -> Workout:
    """Get one workout with its sets and the last performance per exercise."""
    return await service.get_workout(workout_id)


@router.patch("/workouts/{workout_id}")
async def update_workout(service: ServiceDep, workout_id: str, data: WorkoutUpdate) -> Workout:
    """Rename a workout, change its note or its day (also after finishing it)."""
    return await service.update_workout(workout_id, data)


@router.post("/workouts/{workout_id}/finish")
async def finish_workout(service: ServiceDep, workout_id: str) -> Workout:
    """Finish a workout (publishes ``training.workout_finished``)."""
    return await service.finish_workout(workout_id)


@router.delete("/workouts/{workout_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workout(service: ServiceDep, workout_id: str) -> None:
    """Delete a workout with its sets."""
    await service.delete_workout(workout_id)


@router.post("/workouts/{workout_id}/sets", status_code=status.HTTP_201_CREATED)
async def add_set(service: ServiceDep, workout_id: str, data: SetIn) -> WorkoutSet:
    """Add a set to an exercise of the workout (or add the exercise)."""
    return await service.add_set(workout_id, data)


@router.patch("/sets/{set_id}")
async def update_set(service: ServiceDep, set_id: str, data: SetUpdate) -> WorkoutSet:
    """Change weight, repetitions, done or warm-up of a set."""
    return await service.update_set(set_id, data)


@router.delete("/sets/{set_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_set(service: ServiceDep, set_id: str) -> None:
    """Delete a set."""
    await service.delete_set(set_id)
