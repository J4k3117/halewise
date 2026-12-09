# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``exercises`` module (mounted at ``/api``)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.modules.exercises.ports import (
    MUSCLE_GROUP_REGION,
    MUSCLE_GROUPS,
    Exercise,
    ExerciseIn,
    ExerciseService,
    ExerciseUpdate,
    MuscleGroup,
    MuscleGroupInfo,
    body_region_label,
    muscle_group_label,
)

router = APIRouter(
    prefix="/exercises",
    tags=["exercises"],
    generate_unique_id_function=operation_id,
    responses=PROBLEM_RESPONSES,
)


def get_service(scope: ScopeDep) -> ExerciseService:
    """Return the exercise service of the request's scope."""
    return scope.service(ExerciseService)


ServiceDep = Annotated[ExerciseService, Depends(get_service)]


@router.get("/muscle-groups")
async def list_muscle_groups(scope: ScopeDep) -> list[MuscleGroupInfo]:
    """List the muscle groups in display order with their body region (labels in the user's language)."""
    language = await scope.language()
    return [
        MuscleGroupInfo(
            id=group,
            label=muscle_group_label(group, language),
            region=MUSCLE_GROUP_REGION[group],
            region_label=body_region_label(MUSCLE_GROUP_REGION[group], language),
        )
        for group in MUSCLE_GROUPS
    ]


@router.get("")
async def list_exercises(
    service: ServiceDep,
    q: Annotated[str | None, Query(max_length=100, description="Search words (any order).")] = None,
    group: Annotated[MuscleGroup | None, Query(description="Primary muscle group.")] = None,
    ids: Annotated[list[str] | None, Query(description="Only these exercises (in this order).")] = None,
    limit: Annotated[int | None, Query(ge=1, le=500)] = None,
) -> list[Exercise]:
    """List exercises: all, by muscle group, by search words or by IDs."""
    if ids is not None:
        return await service.by_ids(ids)
    return await service.list_exercises(q, group, limit)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_exercise(service: ServiceDep, data: ExerciseIn) -> Exercise:
    """Create a custom exercise."""
    return await service.create(data)


@router.get("/{exercise_id}")
async def get_exercise(service: ServiceDep, exercise_id: str) -> Exercise:
    """Get one exercise."""
    return await service.get(exercise_id)


@router.patch("/{exercise_id}")
async def update_exercise(service: ServiceDep, exercise_id: str, data: ExerciseUpdate) -> Exercise:
    """Rename or re-categorize a custom exercise."""
    return await service.update(exercise_id, data)


@router.delete("/{exercise_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_exercise(service: ServiceDep, exercise_id: str) -> None:
    """Delete a custom exercise (it disappears from routines; logged workouts keep their sets)."""
    await service.delete(exercise_id)
