# SPDX-License-Identifier: AGPL-3.0-only

"""Assistant tools of the ``training`` module (names ``training_<verb>``, see ``halewise.core.tools``)."""

from typing import Any

from pydantic import BaseModel, Field, model_validator

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.i18n import Language, Text, plural, tr
from halewise.core.runtime import Scope
from halewise.core.tools import ToolSpec
from halewise.modules.exercises.ports import Exercise, ExerciseService, muscle_group_label
from halewise.modules.training.ports import (
    Plan,
    PlanIn,
    PlanUpdate,
    RoutineExerciseIn,
    RoutineIn,
    SetIn,
    TrainingService,
    VolumeAnalysis,
    WorkoutStart,
)
from halewise.modules.training.prefill import SetPlan, format_kg, summarize_sets

LINK = "/training"

DEFAULT_PLAN_TEXT = Text("My plan", "Mein Plan")
"""Name of the plan ``training_create_routine`` creates when there is no active plan."""


class LogSetArgs(BaseModel):
    """Arguments of ``training_log_set``."""

    exercise: str = Field(
        min_length=1, max_length=100, description="Exercise name (English or German) or exercise ID."
    )
    reps: int = Field(ge=0, le=1000, description="Repetitions per set.")
    weight_kg: float = Field(default=0.0, ge=0, le=1000, description="Weight per set in kg (0 = bodyweight).")
    sets: int = Field(
        default=1, ge=1, le=20, description="How many identical sets were done, e.g. 3 for '3×10'."
    )
    warmup: bool = Field(default=False, description="Warm-up sets.")


class DeleteSetsArgs(BaseModel):
    """Arguments of ``training_delete_sets``."""

    set_ids: list[str] = Field(min_length=1, max_length=50, description="IDs of the sets to delete.")
    workout_id: str | None = Field(
        default=None, description="Also delete this workout if it has no sets left (used by undo)."
    )


class CreatePlanArgs(BaseModel):
    """Arguments of ``training_create_plan``."""

    name: str = Field(
        min_length=1, max_length=100, description="Plan name in the user's language, e.g. 'Upper/Lower'."
    )
    note: str | None = Field(default=None, max_length=1000, description="Optional note.")
    activate: bool = Field(default=True, description="Make it the active plan.")


class DeletePlanArgs(BaseModel):
    """Arguments of ``training_delete_plan``."""

    plan_id: str = Field(description="ID of the plan to delete.")
    activate_plan_id: str | None = Field(
        default=None, description="Plan to make active again afterwards (used by undo)."
    )


class _Targets(BaseModel):
    target_sets: int = Field(default=3, ge=1, le=20, description="Working sets per exercise.")
    rep_min: int = Field(default=8, ge=1, le=100, description="Lower end of the repetition range.")
    rep_max: int = Field(default=12, ge=1, le=100, description="Upper end of the repetition range.")

    @model_validator(mode="after")
    def _check_range(self) -> "_Targets":
        if self.rep_max < self.rep_min:
            raise ValueError("rep_max must not be below rep_min")
        return self


class CreateRoutineArgs(_Targets):
    """Arguments of ``training_create_routine``."""

    name: str = Field(
        min_length=1, max_length=100, description="Routine name in the user's language, e.g. 'Upper A'."
    )
    exercises: list[str] = Field(
        default_factory=list,
        max_length=30,
        description="Exercise names (English or German, as in the library) in training order; matched to the library.",
    )
    plan_id: str | None = Field(
        default=None,
        description="Plan to add the routine to (default: the active plan; created if none exists).",
    )


class DeleteRoutineArgs(BaseModel):
    """Arguments of ``training_delete_routine``."""

    routine_id: str = Field(description="ID of the routine to delete.")


class AddExerciseArgs(_Targets):
    """Arguments of ``training_add_exercise``."""

    routine_id: str = Field(description="ID of the routine (see training_get_plan).")
    exercise: str = Field(
        min_length=1, max_length=100, description="Exercise name (English or German) or exercise ID."
    )
    rest_s: int | None = Field(default=None, ge=0, le=1800, description="Rest between sets in seconds.")
    rir: int | None = Field(default=None, ge=0, le=10, description="Target repetitions in reserve.")


class RemoveExerciseArgs(BaseModel):
    """Arguments of ``training_remove_exercise``."""

    routine_exercise_id: str = Field(description="ID of the routine entry (not the exercise ID).")


class GetPlanArgs(BaseModel):
    """Arguments of ``training_get_plan``."""

    plan_id: str | None = Field(default=None, description="Plan ID (default: the active plan).")


class GetVolumeArgs(BaseModel):
    """Arguments of ``training_get_volume``."""

    plan_id: str | None = Field(default=None, description="Plan ID (default: the active plan, per week).")
    routine_id: str | None = Field(default=None, description="Routine ID: volume of one session instead.")


async def resolve_exercise(scope: Scope, name: str) -> Exercise | None:
    """Return the library exercise best matching ``name`` (an exercise ID is accepted as well)."""
    service = scope.service(ExerciseService)
    by_id = await service.by_ids([name.strip()])
    if by_id:
        return by_id[0]
    found = await service.search(name, limit=1)
    return found[0] if found else None


def plan_data(plan: Plan) -> dict[str, Any]:
    """Compact JSON of a plan for the model."""
    return {
        "planId": plan.id,
        "name": plan.name,
        "active": plan.active,
        "note": plan.note,
        "nextRoutineId": plan.next_routine_id,
        "routines": [
            {
                "routineId": routine.id,
                "name": routine.name,
                "exercises": [
                    {
                        "routineExerciseId": item.id,
                        "exerciseId": item.exercise_id,
                        "name": item.exercise_name,
                        "sets": item.target_sets,
                        "reps": f"{item.rep_min}-{item.rep_max}",
                        "restS": item.rest_s,
                        "rir": item.rir,
                    }
                    for item in routine.exercises
                ],
            }
            for routine in plan.routines
        ],
    }


async def create_plan(scope: Scope, args: CreatePlanArgs) -> ToolResult:
    """Create a training plan."""
    service = scope.service(TrainingService)
    previous = await service.active_plan()
    plan = await service.create_plan(PlanIn(name=args.name, note=args.note, active=args.activate))
    reactivate = previous.id if previous is not None and plan.active else None
    lang = await scope.language()
    if plan.active:
        summary = tr(
            lang,
            f'Training plan "{plan.name}" created and activated',
            f"Trainingsplan „{plan.name}“ angelegt und aktiviert",
        )
    else:
        summary = tr(lang, f'Training plan "{plan.name}" created', f"Trainingsplan „{plan.name}“ angelegt")
    return ToolResult(
        summary=summary,
        data=plan_data(plan),
        undo=ToolCall(
            name="training_delete_plan", arguments={"plan_id": plan.id, "activate_plan_id": reactivate}
        ),
        link=LINK,
    )


async def delete_plan(scope: Scope, args: DeletePlanArgs) -> ToolResult:
    """Delete a plan (the undo of ``training_create_plan``)."""
    service = scope.service(TrainingService)
    plan = await service.get_plan(args.plan_id)
    await service.delete_plan(args.plan_id)
    if args.activate_plan_id is not None:
        await service.update_plan(args.activate_plan_id, PlanUpdate(active=True))
    lang = await scope.language()
    return ToolResult(
        summary=tr(lang, f'Training plan "{plan.name}" deleted', f"Trainingsplan „{plan.name}“ gelöscht"),
        link=LINK,
    )


async def create_routine(scope: Scope, args: CreateRoutineArgs) -> ToolResult:
    """Create a routine from exercise names."""
    service = scope.service(TrainingService)
    lang = await scope.language()
    created_plan: Plan | None = None
    if args.plan_id is not None:
        plan_id = args.plan_id
        await service.get_plan(plan_id)
    else:
        active = await service.active_plan()
        if active is None:
            created_plan = await service.create_plan(PlanIn(name=DEFAULT_PLAN_TEXT.get(lang), active=True))
            active = created_plan
        plan_id = active.id
    matched: list[dict[str, str]] = []
    unresolved: list[str] = []
    items: list[RoutineExerciseIn] = []
    for name in args.exercises:
        exercise = await resolve_exercise(scope, name)
        if exercise is None:
            unresolved.append(name)
            continue
        matched.append({"requested": name, "exerciseId": exercise.id, "name": exercise.name})
        items.append(
            RoutineExerciseIn(
                exercise_id=exercise.id,
                target_sets=args.target_sets,
                rep_min=args.rep_min,
                rep_max=args.rep_max,
            )
        )
    routine = await service.create_routine(plan_id, RoutineIn(name=args.name, exercises=items))
    count = len(items)
    summary = tr(
        lang,
        f'Routine "{routine.name}" created with {count} {plural(count, "exercise", "exercises")}',
        f"Routine „{routine.name}“ mit {count} {plural(count, 'Übung', 'Übungen')} angelegt",
    )
    if unresolved:
        summary += tr(lang, "; not found: ", "; nicht gefunden: ") + ", ".join(unresolved)
    undo = (
        ToolCall(name="training_delete_plan", arguments={"plan_id": created_plan.id})
        if created_plan is not None
        else ToolCall(name="training_delete_routine", arguments={"routine_id": routine.id})
    )
    return ToolResult(
        summary=summary,
        data={
            "routineId": routine.id,
            "planId": plan_id,
            "planCreated": created_plan is not None,
            "matched": matched,
            "unresolved": unresolved,
        },
        undo=undo,
        link=LINK,
    )


async def delete_routine(scope: Scope, args: DeleteRoutineArgs) -> ToolResult:
    """Delete a routine (the undo of ``training_create_routine``)."""
    service = scope.service(TrainingService)
    routine = await service.get_routine(args.routine_id)
    await service.delete_routine(args.routine_id)
    lang = await scope.language()
    return ToolResult(
        summary=tr(lang, f'Routine "{routine.name}" deleted', f"Routine „{routine.name}“ gelöscht"), link=LINK
    )


async def add_exercise(scope: Scope, args: AddExerciseArgs) -> ToolResult:
    """Append an exercise (by name) to a routine."""
    service = scope.service(TrainingService)
    routine = await service.get_routine(args.routine_id)
    exercise = await resolve_exercise(scope, args.exercise)
    lang = await scope.language()
    if exercise is None:
        return ToolResult(
            summary=tr(
                lang,
                f'Exercise "{args.exercise}" not found - nothing changed',
                f"Übung „{args.exercise}“ nicht gefunden – nichts geändert",
            ),
            data={"unresolved": [args.exercise]},
        )
    item = await service.add_routine_exercise(
        routine.id,
        RoutineExerciseIn(
            exercise_id=exercise.id,
            target_sets=args.target_sets,
            rep_min=args.rep_min,
            rep_max=args.rep_max,
            rest_s=args.rest_s,
            rir=args.rir,
        ),
    )
    reps = f"{item.rep_min}" if item.rep_min == item.rep_max else f"{item.rep_min}–{item.rep_max}"
    return ToolResult(
        summary=tr(
            lang,
            f'{item.exercise_name} ({item.target_sets}×{reps}) added to "{routine.name}"',
            f"{item.exercise_name} ({item.target_sets}×{reps}) zu „{routine.name}“ hinzugefügt",
        ),
        data={"routineExerciseId": item.id, "exerciseId": item.exercise_id, "name": item.exercise_name},
        undo=ToolCall(name="training_remove_exercise", arguments={"routine_exercise_id": item.id}),
        link=LINK,
    )


async def remove_exercise(scope: Scope, args: RemoveExerciseArgs) -> ToolResult:
    """Remove an exercise from its routine (the undo of ``training_add_exercise``)."""
    await scope.service(TrainingService).remove_routine_exercise(args.routine_exercise_id)
    lang = await scope.language()
    return ToolResult(
        summary=tr(lang, "Exercise removed from the routine", "Übung aus der Routine entfernt"), link=LINK
    )


async def get_plan(scope: Scope, args: GetPlanArgs) -> ToolResult:
    """Report a plan with its routines, exercises and the next routine."""
    service = scope.service(TrainingService)
    plan = await service.get_plan(args.plan_id) if args.plan_id is not None else await service.active_plan()
    lang = await scope.language()
    if plan is None:
        return ToolResult(summary=NO_ACTIVE_PLAN.get(lang), data={"plan": None}, link=LINK)
    names = ", ".join(routine.name for routine in plan.routines)
    names = names or tr(lang, "no routines yet", "noch keine Routinen")
    following = next((routine.name for routine in plan.routines if routine.id == plan.next_routine_id), None)
    summary = tr(lang, f'Plan "{plan.name}": {names}', f"Plan „{plan.name}“: {names}")
    if following:
        summary += tr(lang, f" · next: {following}", f" · nächste: {following}")
    return ToolResult(summary=summary, data={"plan": plan_data(plan)}, link=LINK)


NO_ACTIVE_PLAN = Text("No active training plan", "Kein aktiver Trainingsplan")
"""Summary of the read tools when there is no active plan."""

RATING_WORDS: dict[str, Text] = {
    "low": Text("too little", "zu wenig"),
    "optimal": Text("optimal", "optimal"),
    "high": Text("too much", "zu viel"),
}
"""Words of the volume traffic light in ``training_get_volume`` summaries."""


def _sets(value: float, language: Language) -> str:
    text = f"{value:g}"
    return text.replace(".", ",") if language == "de" else text


def volume_summary(analysis: VolumeAnalysis, language: Language) -> str:
    """Summary of a volume analysis, e.g. ``"Volume per week: Chest 4 (too little), Triceps 1.5 (too little)"``."""
    flagged = [
        f"{muscle_group_label(item.group, language)} {_sets(item.sets, language)} "
        f"({RATING_WORDS[item.rating].get(language)})"
        for item in analysis.groups
    ]
    if analysis.per == "week":
        per = tr(language, "per week", "pro Woche")
    else:
        per = tr(language, "per session", "pro Einheit")
    listed = (
        ", ".join(flagged) if flagged else tr(language, "no sets planned yet", "noch keine Sätze geplant")
    )
    return tr(language, f"Volume {per}: {listed}", f"Volumen {per}: {listed}")


def volume_data(analysis: VolumeAnalysis) -> dict[str, Any]:
    """Compact JSON of a volume analysis for the model."""
    return {
        "per": analysis.per,
        "optimalSets": [analysis.min_sets, analysis.max_sets],
        "groups": [
            {"group": item.group, "sets": item.sets, "tonnageKg": item.tonnage_kg, "rating": item.rating}
            for item in analysis.groups
        ],
    }


async def get_volume(scope: Scope, args: GetVolumeArgs) -> ToolResult:
    """Report planned sets and tonnage per muscle group (per week for a plan, per session for a routine)."""
    service = scope.service(TrainingService)
    lang = await scope.language()
    if args.routine_id is not None:
        analysis = await service.routine_volume(args.routine_id)
    else:
        found = await service.plan_volume(args.plan_id)
        if found is None:
            return ToolResult(summary=NO_ACTIVE_PLAN.get(lang), data={"volume": None}, link=LINK)
        analysis = found
    return ToolResult(
        summary=volume_summary(analysis, lang), data={"volume": volume_data(analysis)}, link=LINK
    )


async def log_set(scope: Scope, args: LogSetArgs) -> ToolResult:
    """Log completed sets in today's open workout (started as a free workout if there is none)."""
    service = scope.service(TrainingService)
    exercise = await resolve_exercise(scope, args.exercise)
    lang = await scope.language()
    if exercise is None:
        return ToolResult(
            summary=tr(
                lang,
                f'Exercise "{args.exercise}" not found - nothing logged',
                f"Übung „{args.exercise}“ nicht gefunden – nichts eingetragen",
            ),
            data={"unresolved": [args.exercise]},
        )
    current = await service.open_workout()
    if current is None or current.day != scope.today():
        workout = await service.start_workout(WorkoutStart(free=True))
        created = True
    else:
        workout = current
        created = False
    set_ids: list[str] = []
    for _ in range(args.sets):
        stored = await service.add_set(
            workout.id,
            SetIn(
                exercise_id=exercise.id,
                weight_kg=args.weight_kg,
                reps=args.reps,
                done=True,
                warmup=args.warmup,
            ),
        )
        set_ids.append(stored.id)
    what = summarize_sets([SetPlan(args.weight_kg, args.reps)] * args.sets, lang)
    summary = tr(lang, f"{exercise.name}: {what} logged", f"{exercise.name}: {what} eingetragen")
    if created:
        summary += tr(lang, " (new workout)", " (neues Workout)")
    return ToolResult(
        summary=summary,
        data={
            "workoutId": workout.id,
            "workoutCreated": created,
            "exerciseId": exercise.id,
            "exercise": exercise.name,
            "setIds": set_ids,
            "weightKg": format_kg(args.weight_kg, lang),
        },
        undo=ToolCall(
            name="training_delete_sets",
            arguments={"set_ids": set_ids, "workout_id": workout.id if created else None},
        ),
        link=f"/training/workout/{workout.id}",
    )


async def delete_sets(scope: Scope, args: DeleteSetsArgs) -> ToolResult:
    """Delete logged sets (the undo of ``training_log_set``)."""
    service = scope.service(TrainingService)
    for set_id in args.set_ids:
        await service.delete_set(set_id)
    if args.workout_id is not None:
        workout = await service.get_workout(args.workout_id)
        if not workout.exercises:
            await service.delete_workout(args.workout_id)
    count = len(args.set_ids)
    lang = await scope.language()
    return ToolResult(
        summary=tr(
            lang,
            f"{count} {plural(count, 'set', 'sets')} deleted",
            f"{count} {plural(count, 'Satz', 'Sätze')} gelöscht",
        ),
        link=LINK,
    )


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="training_create_plan",
        description="Create a training plan (e.g. 'Upper/Lower'); by default it becomes the active plan.",
        input_model=CreatePlanArgs,
        handler=create_plan,
        mutates=True,
    ),
    ToolSpec(
        name="training_delete_plan",
        description="Delete a training plan with its routines (logged workouts stay).",
        input_model=DeletePlanArgs,
        handler=delete_plan,
        mutates=True,
    ),
    ToolSpec(
        name="training_create_routine",
        description=(
            "Create a routine (e.g. 'Upper A') in the active plan from a list of exercise names; names are "
            "matched to the exercise library and unknown names are reported back."
        ),
        input_model=CreateRoutineArgs,
        handler=create_routine,
        mutates=True,
    ),
    ToolSpec(
        name="training_delete_routine",
        description="Delete a routine by its ID (logged workouts stay).",
        input_model=DeleteRoutineArgs,
        handler=delete_routine,
        mutates=True,
    ),
    ToolSpec(
        name="training_add_exercise",
        description="Append an exercise (by name or ID) with sets and repetition range to a routine.",
        input_model=AddExerciseArgs,
        handler=add_exercise,
        mutates=True,
    ),
    ToolSpec(
        name="training_remove_exercise",
        description="Remove an exercise entry from a routine by its routine entry ID.",
        input_model=RemoveExerciseArgs,
        handler=remove_exercise,
        mutates=True,
    ),
    ToolSpec(
        name="training_get_plan",
        description="Get a training plan (default: the active one) with routines, exercises and the next routine.",
        input_model=GetPlanArgs,
        handler=get_plan,
    ),
    ToolSpec(
        name="training_get_volume",
        description=(
            "Get the planned working sets and tonnage per muscle group with a traffic light: per week for a plan "
            "(default: the active plan; optimal 10-20 sets) or per session for a routine (more than 10 is too much). "
            "Use it to adjust sets in routines."
        ),
        input_model=GetVolumeArgs,
        handler=get_volume,
    ),
    ToolSpec(
        name="training_log_set",
        description=(
            "Log completed sets of an exercise in today's workout (started if none is open), e.g. "
            "'3×10 lat pulldown at 55 kg' = exercise 'Lat Pulldown', sets 3, reps 10, weight_kg 55."
        ),
        input_model=LogSetArgs,
        handler=log_set,
        mutates=True,
    ),
    ToolSpec(
        name="training_delete_sets",
        description="Delete logged workout sets by their IDs.",
        input_model=DeleteSetsArgs,
        handler=delete_sets,
        mutates=True,
    ),
)
