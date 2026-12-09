# SPDX-License-Identifier: AGPL-3.0-only

"""Assistant tools of the ``exercises`` module (names ``exercises_<verb>``, see ``halewise.core.tools``)."""

from pydantic import BaseModel, Field

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.i18n import tr
from halewise.core.runtime import Scope
from halewise.core.tools import ToolSpec
from halewise.modules.exercises.ports import (
    Equipment,
    Exercise,
    ExerciseIn,
    ExerciseKind,
    ExerciseService,
    ExerciseUpdate,
    MuscleGroup,
    muscle_group_label,
)


class SearchArgs(BaseModel):
    """Arguments of ``exercises_search``."""

    query: str | None = Field(
        default=None,
        max_length=100,
        description="Words of the exercise name (English or German), e.g. 'Lat Pulldown'.",
    )
    group: MuscleGroup | None = Field(
        default=None, description="Only exercises of this primary muscle group."
    )
    limit: int = Field(default=10, ge=1, le=50, description="Maximum number of results.")


class CreateArgs(BaseModel):
    """Arguments of ``exercises_create``."""

    name: str = Field(
        min_length=1, max_length=100, description="Name of the new exercise in the user's language."
    )
    primary_group: MuscleGroup = Field(description="Main muscle group trained.")
    secondary_groups: list[MuscleGroup] = Field(
        default_factory=list, description="Muscle groups that also work."
    )
    equipment: Equipment = Field(default="other", description="What the exercise is done with.")
    kind: ExerciseKind = Field(
        default="weight_reps", description="How sets are measured: weight_reps, reps, time or distance."
    )


class UpdateArgs(BaseModel):
    """Arguments of ``exercises_update`` (omitted fields stay as they are)."""

    exercise_id: str = Field(description="ID of a custom exercise (built-in exercises cannot be changed).")
    name: str | None = Field(
        default=None, min_length=1, max_length=100, description="New name in the user's language."
    )
    primary_group: MuscleGroup | None = Field(default=None, description="New main muscle group.")
    secondary_groups: list[MuscleGroup] | None = Field(
        default=None, max_length=10, description="New secondary muscle groups (replaces the old list)."
    )
    equipment: Equipment | None = Field(default=None, description="New equipment.")


class DeleteArgs(BaseModel):
    """Arguments of ``exercises_delete``."""

    exercise_id: str = Field(description="ID of a custom exercise (built-in exercises cannot be deleted).")


def _brief(exercise: Exercise) -> dict[str, object]:
    return {
        "id": exercise.id,
        "name": exercise.name,
        "primaryGroup": exercise.primary_group,
        "secondaryGroups": list(exercise.secondary_groups),
        "equipment": exercise.equipment,
        "kind": exercise.kind,
        "custom": exercise.custom,
    }


async def search(scope: Scope, args: SearchArgs) -> ToolResult:
    """Find exercises by name and/or muscle group."""
    service = scope.service(ExerciseService)
    if args.query and args.query.strip():
        found = await service.search(args.query, limit=args.limit * 3)
        if args.group is not None:
            found = [exercise for exercise in found if exercise.primary_group == args.group]
        found = found[: args.limit]
    else:
        found = await service.list_exercises(group=args.group, limit=args.limit)
    lang = await scope.language()
    if not found:
        return ToolResult(
            summary=tr(lang, "No matching exercise found", "Keine passende Übung gefunden"),
            data={"exercises": []},
        )
    names = ", ".join(exercise.name for exercise in found[:3])
    rest = len(found) - 3
    more = tr(lang, f" and {rest} more", f" und {rest} weitere") if rest > 0 else ""
    return ToolResult(
        summary=tr(lang, f"Found: {names}{more}", f"Gefunden: {names}{more}"),
        data={"exercises": [_brief(item) for item in found]},
    )


async def create(scope: Scope, args: CreateArgs) -> ToolResult:
    """Create a custom exercise."""
    exercise = await scope.service(ExerciseService).create(
        ExerciseIn(
            name=args.name,
            primary_group=args.primary_group,
            secondary_groups=args.secondary_groups,
            equipment=args.equipment,
            kind=args.kind,
        )
    )
    lang = await scope.language()
    label = muscle_group_label(exercise.primary_group, lang)
    return ToolResult(
        summary=tr(
            lang,
            f'Exercise "{exercise.name}" ({label}) created',
            f"Übung „{exercise.name}“ ({label}) angelegt",
        ),
        data={"exercise": _brief(exercise)},
        undo=ToolCall(name="exercises_delete", arguments={"exercise_id": exercise.id}),
        link="/training",
    )


async def update(scope: Scope, args: UpdateArgs) -> ToolResult:
    """Change name, muscle groups or equipment of a custom exercise; the undo restores the old values."""
    service = scope.service(ExerciseService)
    before = await service.get(args.exercise_id)
    exercise = await service.update(
        args.exercise_id,
        ExerciseUpdate(
            name=args.name,
            primary_group=args.primary_group,
            secondary_groups=args.secondary_groups,
            equipment=args.equipment,
        ),
    )
    lang = await scope.language()
    label = muscle_group_label(exercise.primary_group, lang)
    return ToolResult(
        summary=tr(
            lang,
            f'Exercise "{exercise.name}" ({label}) changed',
            f"Übung „{exercise.name}“ ({label}) geändert",
        ),
        data={"exercise": _brief(exercise)},
        undo=ToolCall(
            name="exercises_update",
            arguments={
                "exercise_id": before.id,
                "name": before.name,
                "primary_group": before.primary_group,
                "secondary_groups": list(before.secondary_groups),
                "equipment": before.equipment,
            },
        ),
        link="/training",
    )


async def delete(scope: Scope, args: DeleteArgs) -> ToolResult:
    """Delete a custom exercise (the undo of ``exercises_create``)."""
    service = scope.service(ExerciseService)
    exercise = await service.get(args.exercise_id)
    await service.delete(args.exercise_id)
    lang = await scope.language()
    return ToolResult(
        summary=tr(lang, f'Exercise "{exercise.name}" deleted', f"Übung „{exercise.name}“ gelöscht"),
        link="/training",
    )


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="exercises_search",
        description=(
            "Search the exercise library (English and German names; results use the user's language) by words "
            "and/or primary muscle group; returns IDs, muscle groups and equipment. Tolerates typos and umlaut "
            "spellings (ae/ä)."
        ),
        input_model=SearchArgs,
        handler=search,
    ),
    ToolSpec(
        name="exercises_create",
        description=(
            "Create a custom exercise with a name in the user's language, primary and secondary muscle groups."
        ),
        input_model=CreateArgs,
        handler=create,
        mutates=True,
    ),
    ToolSpec(
        name="exercises_update",
        description=(
            "Change the name, primary/secondary muscle groups or equipment of a custom exercise (built-in exercises "
            "cannot be changed), e.g. to move a row to 'upper_back'."
        ),
        input_model=UpdateArgs,
        handler=update,
        mutates=True,
    ),
    ToolSpec(
        name="exercises_delete",
        description="Delete a custom exercise by its ID (also removes it from routines; workout history stays).",
        input_model=DeleteArgs,
        handler=delete,
        mutates=True,
    ),
)
