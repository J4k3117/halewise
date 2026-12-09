# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``training`` module: the only file other modules may import.

Ports change additively only (update the fake and the contract tests in the same commit).
"""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Literal, Protocol, Self

from pydantic import Field, model_validator

from halewise.contracts.base import ContractModel
from halewise.core.i18n import Text
from halewise.modules.exercises.ports import BodyRegion, ExerciseKind, MuscleGroup

DELETED_EXERCISE_TEXT = Text("Deleted exercise", "Gelöschte Übung")
"""Name shown for an exercise that no longer exists in the library (in the user's language)."""

FREE_WORKOUT_TEXT = Text("Free workout", "Freies Training")
"""Name of a workout started without a routine (stored in the user's language at the start)."""

DELETED_EXERCISE_NAME = DELETED_EXERCISE_TEXT.de
"""German variant of :data:`DELETED_EXERCISE_TEXT` (kept for compatibility)."""

FREE_WORKOUT_NAME = FREE_WORKOUT_TEXT.de
"""German variant of :data:`FREE_WORKOUT_TEXT` (kept for compatibility)."""


class RoutineExerciseIn(ContractModel):
    """An exercise to add to a routine."""

    exercise_id: str
    """ID of the exercise (``exercises`` module)."""
    target_sets: int = Field(default=3, ge=1, le=20)
    rep_min: int = Field(default=8, ge=1, le=100)
    """Lower end of the repetition range."""
    rep_max: int = Field(default=12, ge=1, le=100)
    """Upper end of the repetition range."""
    rir: int | None = Field(default=None, ge=0, le=10)
    """Target repetitions in reserve (optional)."""
    rest_s: int | None = Field(default=None, ge=0, le=1800)
    """Rest after each set in seconds (optional; the workout view defaults to 90 s)."""
    superset: int | None = Field(default=None, ge=1, le=20)
    """Superset group: consecutive exercises with the same number are done back to back."""
    weight_step_kg: float = Field(default=2.5, ge=0.25, le=50)
    """Weight added when every working set reaches ``rep_max`` (double progression)."""

    @model_validator(mode="after")
    def _check_range(self) -> Self:
        if self.rep_max < self.rep_min:
            raise ValueError("rep_max must not be below rep_min")
        return self


class RoutineExerciseUpdate(ContractModel):
    """Changes to a routine exercise; omitted fields stay, ``null`` clears the optional ones."""

    target_sets: int | None = Field(default=None, ge=1, le=20)
    rep_min: int | None = Field(default=None, ge=1, le=100)
    rep_max: int | None = Field(default=None, ge=1, le=100)
    rir: int | None = Field(default=None, ge=0, le=10)
    rest_s: int | None = Field(default=None, ge=0, le=1800)
    superset: int | None = Field(default=None, ge=1, le=20)
    weight_step_kg: float | None = Field(default=None, ge=0.25, le=50)


class Progression(ContractModel):
    """How an exercise developed: trend of the latest performance and the double-progression suggestion."""

    trend: Literal["up", "flat", "down"] | None = None
    """Latest performance vs. the one before (estimated 1RM by Epley, then volume); ``None`` before two."""
    estimated_1rm_kg: float | None = None
    """Best Epley estimate of the latest performance."""
    suggested_weight_kg: float | None = None
    """Next weight once every working set reached ``rep_max`` (heaviest weight + step), else ``None``."""


class RoutineExercise(ContractModel):
    """An exercise of a routine with its targets."""

    id: str
    routine_id: str
    exercise_id: str
    exercise_name: str
    """Library name in the user's language (:data:`DELETED_EXERCISE_TEXT` if the exercise no longer exists)."""
    primary_group: MuscleGroup | None = None
    position: int
    target_sets: int
    rep_min: int
    rep_max: int
    rir: int | None = None
    rest_s: int | None = None
    superset: int | None = None
    weight_step_kg: float = 2.5
    progression: Progression | None = None
    """Progression from the finished workouts with this exercise."""


class RoutineIn(ContractModel):
    """A new routine (e.g. "Upper body A")."""

    name: str = Field(min_length=1, max_length=100)
    exercises: list[RoutineExerciseIn] = Field(default_factory=list, max_length=50)


class RoutineUpdate(ContractModel):
    """Changes to a routine."""

    name: str | None = Field(default=None, min_length=1, max_length=100)


class Routine(ContractModel):
    """A routine of a plan with its exercises in order."""

    id: str
    plan_id: str
    name: str
    position: int
    exercises: list[RoutineExercise]


class PlanIn(ContractModel):
    """A new training plan (e.g. "4er-Split")."""

    name: str = Field(min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=1000)
    active: bool | None = None
    """Make it the active plan (default: only if there is no active plan yet)."""


class PlanUpdate(ContractModel):
    """Changes to a plan; ``active: true`` makes it the (only) active plan."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=1000)
    active: bool | None = None


class Plan(ContractModel):
    """A training plan with its routines in order."""

    id: str
    name: str
    active: bool
    """Exactly one plan is active (the one the workout start suggests routines from)."""
    note: str | None = None
    routines: list[Routine]
    next_routine_id: str | None = None
    """Routine to train next: the one after the most recently finished one (rotation by position)."""


class Reorder(ContractModel):
    """New order of items (all IDs of the container, in the wanted order)."""

    ids: list[str] = Field(max_length=100)


class SetValues(ContractModel):
    """Weight and repetitions of a completed set."""

    weight_kg: float
    reps: int
    warmup: bool = False


class LastPerformance(ContractModel):
    """The completed sets of an exercise in the most recent earlier workout."""

    workout_id: str
    day: date
    sets: list[SetValues]
    summary: str
    """Summary in the user's number format, e.g. ``"3×8 @ 62.5 kg"`` (warm-up sets left out)."""


class WorkoutSet(ContractModel):
    """One set of a workout."""

    id: str
    workout_id: str
    exercise_id: str
    position: int
    """Position of the exercise in the workout."""
    set_index: int
    """Order of the set within the exercise."""
    weight_kg: float
    reps: int
    done: bool
    """Counts as performed; finishing the workout sets it for every set with repetitions."""
    warmup: bool


class WorkoutExercise(ContractModel):
    """An exercise of a workout with its sets, the routine's targets and the last performance."""

    exercise_id: str
    exercise_name: str
    primary_group: MuscleGroup | None = None
    kind: ExerciseKind | None = None
    position: int
    target_sets: int | None = None
    rep_min: int | None = None
    rep_max: int | None = None
    rir: int | None = None
    rest_s: int | None = None
    """Rest after each set from the routine (the UI defaults to 90 s)."""
    sets: list[WorkoutSet]
    last: LastPerformance | None = None
    progression: Progression | None = None
    """Progression up to this workout (``last`` vs. the time before; suggestion needs a routine target)."""


class Workout(ContractModel):
    """A training session with its exercises in order."""

    id: str
    routine_id: str | None = None
    plan_id: str | None = None
    name: str
    day: date
    started_at: datetime
    finished_at: datetime | None = None
    note: str | None = None
    exercises: list[WorkoutExercise]


class WorkoutSummary(ContractModel):
    """A workout in a list (history)."""

    id: str
    name: str
    day: date
    started_at: datetime
    finished_at: datetime | None = None
    exercise_count: int
    done_sets: int
    """Completed working sets (no warm-ups)."""


class WorkoutStart(ContractModel):
    """Start a workout: from a routine (default: the next routine of the active plan) or empty."""

    routine_id: str | None = None
    free: bool = False
    """Start without routine, even if the active plan has one."""


class WorkoutUpdate(ContractModel):
    """Changes to a workout (also after it was finished)."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=1000)
    day: date | None = None


class SetIn(ContractModel):
    """A new set; omitted values are taken from the previous set of the exercise."""

    exercise_id: str
    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    reps: int | None = Field(default=None, ge=0, le=1000)
    done: bool = False
    warmup: bool = False


class SetUpdate(ContractModel):
    """Changes to a set."""

    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    reps: int | None = Field(default=None, ge=0, le=1000)
    done: bool | None = None
    warmup: bool | None = None


class MuscleVolume(ContractModel):
    """Working sets and tonnage of one muscle group (secondary groups count half) with its rating."""

    group: MuscleGroup
    sets: float
    tonnage_kg: float
    """Planned weight × reps (from the last time each exercise was done; 0 for new exercises)."""
    rating: Literal["low", "optimal", "high"]
    """Traffic light: too little (yellow), optimal (green), too much (red)."""
    region: BodyRegion | None = None
    """Body region the group belongs to (for grouped displays)."""
    done_sets: float | None = None
    """Working sets actually done in the current week, Monday to today (weekly plan volume only)."""
    done_rating: Literal["low", "optimal", "high"] | None = None
    """Traffic light of the done sets against the same limits (weekly plan volume only): green as soon as the
    lower limit is reached, even if the plan asks for more."""
    min_sets: int | None = None
    """Fewest optimal sets of this group (per week; ``None`` per session)."""
    max_sets: int | None = None
    """Most optimal sets of this group."""


class VolumeAnalysis(ContractModel):
    """Planned volume per muscle group: per week for a plan, per session for a routine."""

    per: Literal["week", "session"]
    min_sets: int | None = None
    """Fewest optimal sets (``None`` per session: only too much is flagged)."""
    max_sets: int
    """Most optimal sets."""
    groups: list[MuscleVolume]
    """Muscle groups with planned sets, in display order."""


class ExercisePoint(ContractModel):
    """One workout of an exercise in its history."""

    workout_id: str
    day: date
    best_weight_kg: float
    """Heaviest working set (more repetitions win a tie)."""
    best_reps: int
    estimated_1rm_kg: float
    """Best Epley estimate of the working sets."""
    volume_kg: float
    """Weight × reps of the working sets (repetitions when no weight is used)."""


class PersonalRecord(ContractModel):
    """A personal record of an exercise."""

    value: float
    day: date
    workout_id: str


class ExerciseStats(ContractModel):
    """History and personal records of one exercise (finished, counted sets only)."""

    exercise_id: str
    exercise_name: str
    points: list[ExercisePoint]
    """Oldest first."""
    best_1rm: PersonalRecord | None = None
    best_volume: PersonalRecord | None = None
    heaviest: PersonalRecord | None = None
    """Heaviest working weight."""


class TrainedExercise(ContractModel):
    """An exercise with logged sets (for the statistics picker)."""

    exercise_id: str
    exercise_name: str
    sessions: int
    last_day: date


class GroupSets(ContractModel):
    """Working sets of a muscle group (secondary groups count half)."""

    group: MuscleGroup
    sets: float


class WeekStats(ContractModel):
    """What was actually trained in one week (Monday to Sunday)."""

    week_start: date
    workouts: int
    tonnage_kg: float
    """Moved load: weight × reps of all working sets."""
    groups: list[GroupSets]


class TrainingService(Protocol):
    """Plans, routines, workouts and per-exercise history."""

    async def list_plans(self) -> list[Plan]:
        """Return all plans, the active one first, then by creation."""
        ...

    async def active_plan(self) -> Plan | None:
        """Return the active plan (``None`` if there is none)."""
        ...

    async def get_plan(self, plan_id: str) -> Plan:
        """Return one plan.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def create_plan(self, data: PlanIn) -> Plan:
        """Create a plan (it becomes active if requested or if no plan is active)."""
        ...

    async def update_plan(self, plan_id: str, data: PlanUpdate) -> Plan:
        """Rename a plan, change its note or make it the active plan."""
        ...

    async def delete_plan(self, plan_id: str) -> None:
        """Delete a plan with its routines (workouts stay in the history)."""
        ...

    async def reorder_routines(self, plan_id: str, routine_ids: Sequence[str]) -> Plan:
        """Put the routines of a plan in the given order.

        Raises:
            ValidationFailedError: If ``routine_ids`` is not exactly the plan's routines.
        """
        ...

    async def create_routine(self, plan_id: str, data: RoutineIn) -> Routine:
        """Append a routine (optionally with exercises) to a plan."""
        ...

    async def get_routine(self, routine_id: str) -> Routine:
        """Return one routine with its exercises."""
        ...

    async def update_routine(self, routine_id: str, data: RoutineUpdate) -> Routine:
        """Rename a routine."""
        ...

    async def delete_routine(self, routine_id: str) -> None:
        """Delete a routine (workouts stay in the history)."""
        ...

    async def add_routine_exercise(self, routine_id: str, data: RoutineExerciseIn) -> RoutineExercise:
        """Append an exercise to a routine.

        Raises:
            NotFoundError: If the routine or the exercise does not exist.
        """
        ...

    async def update_routine_exercise(
        self, routine_exercise_id: str, data: RoutineExerciseUpdate
    ) -> RoutineExercise:
        """Change the targets of a routine exercise."""
        ...

    async def remove_routine_exercise(self, routine_exercise_id: str) -> None:
        """Remove an exercise from its routine."""
        ...

    async def reorder_routine_exercises(
        self, routine_id: str, routine_exercise_ids: Sequence[str]
    ) -> Routine:
        """Put the exercises of a routine in the given order."""
        ...

    async def trained_exercises(self) -> list[TrainedExercise]:
        """Return the exercises with counted sets, most recently trained first."""
        ...

    async def exercise_stats(self, exercise_id: str) -> ExerciseStats:
        """Return the history and personal records of an exercise.

        Raises:
            NotFoundError: If the exercise does not exist.
        """
        ...

    async def weekly_stats(self, weeks: int = 12) -> list[WeekStats]:
        """Return tonnage, workouts and sets per muscle group of the last ``weeks`` weeks, oldest first."""
        ...

    async def plan_volume(self, plan_id: str | None = None) -> VolumeAnalysis | None:
        """Return the planned weekly volume of a plan (default: the active one; every routine once a week).

        Raises:
            NotFoundError: If the plan does not exist.
        """
        ...

    async def routine_volume(self, routine_id: str) -> VolumeAnalysis:
        """Return the planned volume of one session of a routine.

        Raises:
            NotFoundError: If the routine does not exist.
        """
        ...

    async def next_routine(self, plan_id: str | None = None) -> Routine | None:
        """Return the routine to train next in the plan (default: the active plan)."""
        ...

    async def recent_exercise_ids(self, limit: int = 20) -> list[str]:
        """Return the IDs of the exercises used most recently (workouts and routines), newest first."""
        ...

    async def start_workout(self, data: WorkoutStart) -> Workout:
        """Start a workout; every exercise is prefilled with its sets of the last time.

        Without history an exercise gets its target sets at the lower end of the repetition range and 0 kg.
        """
        ...

    async def open_workout(self) -> Workout | None:
        """Return the most recently started workout that is not finished yet.

        Workouts left open on an earlier day are finished first (also by ``start_workout`` and ``list_workouts``).
        """
        ...

    async def get_workout(self, workout_id: str) -> Workout:
        """Return one workout with its sets and the last performance per exercise."""
        ...

    async def list_workouts(
        self, start: date | None = None, end: date | None = None, limit: int = 50
    ) -> list[WorkoutSummary]:
        """Return workouts between ``start`` and ``end`` (inclusive), newest first."""
        ...

    async def update_workout(self, workout_id: str, data: WorkoutUpdate) -> Workout:
        """Rename a workout, change its note or its day."""
        ...

    async def finish_workout(self, workout_id: str) -> Workout:
        """Finish a workout and publish ``training.workout_finished`` (no-op if already finished).

        Every set with repetitions counts as done; skipped sets are deleted by the user beforehand.
        """
        ...

    async def delete_workout(self, workout_id: str) -> None:
        """Delete a workout with its sets and publish ``training.workout_deleted``.

        Changes to a finished workout (``update_workout`` and the set methods) publish ``training.workout_updated``.
        """
        ...

    async def add_set(self, workout_id: str, data: SetIn) -> WorkoutSet:
        """Append a set to an exercise of the workout (or add the exercise)."""
        ...

    async def update_set(self, set_id: str, data: SetUpdate) -> WorkoutSet:
        """Change weight, repetitions, done or warm-up of a set."""
        ...

    async def delete_set(self, set_id: str) -> None:
        """Delete a set."""
        ...
