# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.training.ports.TrainingService`."""

from collections.abc import Callable, Iterable, Sequence
from datetime import date, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import distinct_on

from halewise.contracts.events import WorkoutDeleted, WorkoutFinished, WorkoutUpdated
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.i18n import Text
from halewise.core.runtime import Scope
from halewise.modules.exercises.ports import (
    MUSCLE_GROUP_REGION,
    MUSCLE_GROUPS,
    VOLUME_LIMITS,
    Exercise,
    ExerciseService,
    counts_as_working_set,
)
from halewise.modules.training.models import (
    TrainingPlan,
    TrainingRoutine,
    TrainingRoutineExercise,
    TrainingSet,
    TrainingWorkout,
)
from halewise.modules.training.ports import (
    DELETED_EXERCISE_TEXT,
    FREE_WORKOUT_TEXT,
    ExercisePoint,
    ExerciseStats,
    GroupSets,
    LastPerformance,
    MuscleVolume,
    PersonalRecord,
    Plan,
    PlanIn,
    PlanUpdate,
    Progression,
    Routine,
    RoutineExercise,
    RoutineExerciseIn,
    RoutineExerciseUpdate,
    RoutineIn,
    RoutineUpdate,
    SetIn,
    SetUpdate,
    SetValues,
    TrainedExercise,
    VolumeAnalysis,
    WeekStats,
    Workout,
    WorkoutExercise,
    WorkoutSet,
    WorkoutStart,
    WorkoutSummary,
    WorkoutUpdate,
)
from halewise.modules.training.prefill import DEFAULT_REPS, SetPlan, prefill_sets, summarize_sets
from halewise.modules.training.progression import estimated_1rm, suggest_weight, trend
from halewise.modules.training.rotation import next_routine_id
from halewise.modules.training.stats import session_point, tonnage, week_start, week_starts
from halewise.modules.training.volume import (
    SESSION_MAX_SETS,
    WEEK_MAX_SETS,
    WEEK_MIN_SETS,
    GroupVolume,
    PlannedExercise,
    group_volume,
    planned_tonnage,
    rate_session,
    rate_week,
)

_PLAN_NOT_FOUND = Text("This training plan does not exist.", "Diesen Trainingsplan gibt es nicht.")
_ROUTINE_NOT_FOUND = Text("This routine does not exist.", "Diese Routine gibt es nicht.")
_ROUTINE_EXERCISE_NOT_FOUND = Text(
    "This exercise is not (or no longer) in the routine.", "Diese Übung ist nicht (mehr) in der Routine."
)
_WORKOUT_NOT_FOUND = Text("This workout does not exist.", "Dieses Workout gibt es nicht.")
_SET_NOT_FOUND = Text("This set does not exist.", "Diesen Satz gibt es nicht.")


def _clean(text: str) -> str:
    return " ".join(text.split())


def _set_dto(row: TrainingSet) -> WorkoutSet:
    return WorkoutSet(
        id=row.id,
        workout_id=row.workout_id,
        exercise_id=row.exercise_id,
        position=row.position,
        set_index=row.set_index,
        weight_kg=row.weight_kg,
        reps=row.reps,
        done=row.done,
        warmup=row.warmup,
    )


def _plans(values: Iterable[SetValues]) -> list[SetPlan]:
    return [SetPlan(item.weight_kg, item.reps, item.warmup) for item in values]


def _progression(
    recent: Sequence[list[SetPlan]], rep_max: int | None, step_kg: float | None
) -> Progression | None:
    """Progression from the latest performances of an exercise (newest first); ``None`` without history."""
    if not recent:
        return None
    latest = recent[0]
    previous = recent[1] if len(recent) > 1 else []
    return Progression(
        trend=trend(previous, latest),
        estimated_1rm_kg=round(estimated_1rm(latest), 1) or None,
        suggested_weight_kg=suggest_weight(latest, rep_max, step_kg)
        if rep_max is not None and step_kg is not None
        else None,
    )


def _check_order(current: Iterable[str], wanted: Sequence[str]) -> None:
    if sorted(current) != sorted(wanted) or len(set(wanted)) != len(wanted):
        raise ValidationFailedError(
            Text(
                "The new order must contain exactly the existing entries.",
                "Die neue Reihenfolge muss genau die vorhandenen Einträge enthalten.",
            )
        )


class TrainingServiceImpl:
    """Plans, routines and workouts backed by the ``training_*`` tables."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    # Lookups ----------------------------------------------------------------------------------------
    async def _deleted_name(self) -> str:
        """Name shown for an exercise that no longer exists, in the user's language."""
        return DELETED_EXERCISE_TEXT.get(await self._scope.language())

    async def _exercises(self, exercise_ids: Iterable[str]) -> dict[str, Exercise]:
        found = await self._scope.service(ExerciseService).by_ids(list(dict.fromkeys(exercise_ids)))
        return {exercise.id: exercise for exercise in found}

    async def _plan_row(self, plan_id: str) -> TrainingPlan:
        row = await self._scope.session.get(TrainingPlan, plan_id)
        if row is None:
            raise NotFoundError(_PLAN_NOT_FOUND)
        return row

    async def _routine_row(self, routine_id: str) -> TrainingRoutine:
        row = await self._scope.session.get(TrainingRoutine, routine_id)
        if row is None:
            raise NotFoundError(_ROUTINE_NOT_FOUND)
        return row

    async def _routine_exercise_row(self, routine_exercise_id: str) -> TrainingRoutineExercise:
        row = await self._scope.session.get(TrainingRoutineExercise, routine_exercise_id)
        if row is None:
            raise NotFoundError(_ROUTINE_EXERCISE_NOT_FOUND)
        return row

    async def _routine_rows(self, plan_ids: Sequence[str]) -> list[TrainingRoutine]:
        if not plan_ids:
            return []
        query = (
            select(TrainingRoutine)
            .where(TrainingRoutine.plan_id.in_(plan_ids))
            .order_by(TrainingRoutine.position, TrainingRoutine.created_at)
        )
        return list((await self._scope.session.scalars(query)).all())

    async def _routine_exercise_rows(self, routine_ids: Sequence[str]) -> list[TrainingRoutineExercise]:
        if not routine_ids:
            return []
        query = (
            select(TrainingRoutineExercise)
            .where(TrainingRoutineExercise.routine_id.in_(routine_ids))
            .order_by(TrainingRoutineExercise.position, TrainingRoutineExercise.created_at)
        )
        return list((await self._scope.session.scalars(query)).all())

    async def _last_trained_routine(self, plan_id: str) -> str | None:
        query = (
            select(TrainingWorkout.routine_id)
            .where(
                TrainingWorkout.plan_id == plan_id,
                TrainingWorkout.routine_id.is_not(None),
                TrainingWorkout.finished_at.is_not(None),
            )
            .order_by(TrainingWorkout.finished_at.desc())
            .limit(1)
        )
        return await self._scope.session.scalar(query)

    # DTO assembly -----------------------------------------------------------------------------------
    @staticmethod
    def _routine_exercise_dto(
        row: TrainingRoutineExercise,
        exercises: dict[str, Exercise],
        recent: Sequence[list[SetPlan]],
        deleted_name: str,
    ) -> RoutineExercise:
        exercise = exercises.get(row.exercise_id)
        return RoutineExercise(
            id=row.id,
            routine_id=row.routine_id,
            exercise_id=row.exercise_id,
            exercise_name=exercise.name if exercise is not None else deleted_name,
            primary_group=exercise.primary_group if exercise is not None else None,
            position=row.position,
            target_sets=row.target_sets,
            rep_min=row.rep_min,
            rep_max=row.rep_max,
            rir=row.rir,
            rest_s=row.rest_s,
            superset=row.superset,
            weight_step_kg=row.weight_step_kg,
            progression=_progression(recent, row.rep_max, row.weight_step_kg),
        )

    async def _routine_dtos(self, routines: Sequence[TrainingRoutine]) -> list[Routine]:
        items = await self._routine_exercise_rows([routine.id for routine in routines])
        exercises = await self._exercises(item.exercise_id for item in items)
        recent = await self._recent_performances([item.exercise_id for item in items])
        deleted_name = await self._deleted_name()
        by_routine: dict[str, list[RoutineExercise]] = {routine.id: [] for routine in routines}
        for item in items:
            by_routine[item.routine_id].append(
                self._routine_exercise_dto(item, exercises, recent.get(item.exercise_id, []), deleted_name)
            )
        return [
            Routine(
                id=routine.id,
                plan_id=routine.plan_id,
                name=routine.name,
                position=routine.position,
                exercises=by_routine[routine.id],
            )
            for routine in routines
        ]

    async def _plan_dtos(self, plans: Sequence[TrainingPlan]) -> list[Plan]:
        routines = await self._routine_dtos(await self._routine_rows([plan.id for plan in plans]))
        result: list[Plan] = []
        for plan in plans:
            own = [routine for routine in routines if routine.plan_id == plan.id]
            last = await self._last_trained_routine(plan.id) if own else None
            result.append(
                Plan(
                    id=plan.id,
                    name=plan.name,
                    active=plan.active,
                    note=plan.note,
                    routines=own,
                    next_routine_id=next_routine_id([routine.id for routine in own], last),
                )
            )
        return result

    async def _plan_dto(self, plan: TrainingPlan) -> Plan:
        return (await self._plan_dtos([plan]))[0]

    async def _routine_dto(self, routine: TrainingRoutine) -> Routine:
        return (await self._routine_dtos([routine]))[0]

    # Plans ------------------------------------------------------------------------------------------
    async def list_plans(self) -> list[Plan]:
        """Return all plans, the active one first, then by creation."""
        query = select(TrainingPlan).order_by(TrainingPlan.active.desc(), TrainingPlan.created_at)
        return await self._plan_dtos(list((await self._scope.session.scalars(query)).all()))

    async def active_plan(self) -> Plan | None:
        """Return the active plan."""
        query = select(TrainingPlan).where(TrainingPlan.active.is_(True)).order_by(TrainingPlan.created_at)
        row = (await self._scope.session.scalars(query.limit(1))).first()
        return await self._plan_dto(row) if row is not None else None

    async def get_plan(self, plan_id: str) -> Plan:
        """Return one plan."""
        return await self._plan_dto(await self._plan_row(plan_id))

    async def _activate(self, plan: TrainingPlan) -> None:
        await self._scope.session.execute(
            update(TrainingPlan).where(TrainingPlan.id != plan.id).values(active=False)
        )
        plan.active = True

    async def create_plan(self, data: PlanIn) -> Plan:
        """Create a plan (active if requested or if no plan is active yet)."""
        has_active = await self._scope.session.scalar(
            select(func.count()).select_from(TrainingPlan).where(TrainingPlan.active.is_(True))
        )
        row = TrainingPlan(name=_clean(data.name), note=data.note, active=False)
        self._scope.session.add(row)
        await self._scope.session.flush()
        if data.active or (data.active is None and not has_active):
            await self._activate(row)
            await self._scope.session.flush()
        return await self._plan_dto(row)

    async def update_plan(self, plan_id: str, data: PlanUpdate) -> Plan:
        """Rename a plan, change its note or (de)activate it."""
        row = await self._plan_row(plan_id)
        if data.name is not None:
            row.name = _clean(data.name)
        if "note" in data.model_fields_set:
            row.note = data.note
        if data.active is True:
            await self._activate(row)
        elif data.active is False:
            row.active = False
        await self._scope.session.flush()
        return await self._plan_dto(row)

    async def delete_plan(self, plan_id: str) -> None:
        """Delete a plan with its routines (workouts stay)."""
        result = await self._scope.session.execute(
            delete(TrainingPlan).where(TrainingPlan.id == plan_id).returning(TrainingPlan.id)
        )
        if result.first() is None:
            raise NotFoundError(_PLAN_NOT_FOUND)

    async def reorder_routines(self, plan_id: str, routine_ids: Sequence[str]) -> Plan:
        """Put the routines of a plan in the given order."""
        plan = await self._plan_row(plan_id)
        rows = await self._routine_rows([plan_id])
        _check_order((row.id for row in rows), routine_ids)
        by_id = {row.id: row for row in rows}
        for position, routine_id in enumerate(routine_ids):
            by_id[routine_id].position = position
        await self._scope.session.flush()
        return await self._plan_dto(plan)

    # Routines ---------------------------------------------------------------------------------------
    async def create_routine(self, plan_id: str, data: RoutineIn) -> Routine:
        """Append a routine (optionally with exercises) to a plan."""
        await self._plan_row(plan_id)
        last = await self._scope.session.scalar(
            select(func.max(TrainingRoutine.position)).where(TrainingRoutine.plan_id == plan_id)
        )
        row = TrainingRoutine(
            plan_id=plan_id, name=_clean(data.name), position=(last + 1) if last is not None else 0
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        for item in data.exercises:
            await self.add_routine_exercise(row.id, item)
        return await self._routine_dto(row)

    async def get_routine(self, routine_id: str) -> Routine:
        """Return one routine with its exercises."""
        return await self._routine_dto(await self._routine_row(routine_id))

    async def update_routine(self, routine_id: str, data: RoutineUpdate) -> Routine:
        """Rename a routine."""
        row = await self._routine_row(routine_id)
        if data.name is not None:
            row.name = _clean(data.name)
        await self._scope.session.flush()
        return await self._routine_dto(row)

    async def delete_routine(self, routine_id: str) -> None:
        """Delete a routine (workouts stay)."""
        result = await self._scope.session.execute(
            delete(TrainingRoutine).where(TrainingRoutine.id == routine_id).returning(TrainingRoutine.id)
        )
        if result.first() is None:
            raise NotFoundError(_ROUTINE_NOT_FOUND)

    # Routine exercises ------------------------------------------------------------------------------
    async def add_routine_exercise(self, routine_id: str, data: RoutineExerciseIn) -> RoutineExercise:
        """Append an exercise to a routine."""
        await self._routine_row(routine_id)
        exercise = await self._scope.service(ExerciseService).get(data.exercise_id)
        last = await self._scope.session.scalar(
            select(func.max(TrainingRoutineExercise.position)).where(
                TrainingRoutineExercise.routine_id == routine_id
            )
        )
        row = TrainingRoutineExercise(
            routine_id=routine_id,
            exercise_id=exercise.id,
            position=(last + 1) if last is not None else 0,
            target_sets=data.target_sets,
            rep_min=data.rep_min,
            rep_max=data.rep_max,
            rir=data.rir,
            rest_s=data.rest_s,
            superset=data.superset,
            weight_step_kg=data.weight_step_kg,
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        recent = await self._recent_performances([exercise.id])
        return self._routine_exercise_dto(
            row, {exercise.id: exercise}, recent.get(exercise.id, []), await self._deleted_name()
        )

    async def update_routine_exercise(
        self, routine_exercise_id: str, data: RoutineExerciseUpdate
    ) -> RoutineExercise:
        """Change the targets of a routine exercise."""
        row = await self._routine_exercise_row(routine_exercise_id)
        fields = data.model_fields_set
        if data.target_sets is not None:
            row.target_sets = data.target_sets
        if data.rep_min is not None:
            row.rep_min = data.rep_min
        if data.rep_max is not None:
            row.rep_max = data.rep_max
        if row.rep_max < row.rep_min:
            if data.rep_max is None:
                row.rep_max = row.rep_min
            elif data.rep_min is None:
                row.rep_min = row.rep_max
            else:
                raise ValidationFailedError(
                    Text(
                        "The repetition range is invalid (max. below min.).",
                        "Der Wiederholungsbereich ist ungültig (max. kleiner als min.).",
                    )
                )
        if "rir" in fields:
            row.rir = data.rir
        if "rest_s" in fields:
            row.rest_s = data.rest_s
        if "superset" in fields:
            row.superset = data.superset
        if data.weight_step_kg is not None:
            row.weight_step_kg = data.weight_step_kg
        await self._scope.session.flush()
        recent = await self._recent_performances([row.exercise_id])
        return self._routine_exercise_dto(
            row,
            await self._exercises([row.exercise_id]),
            recent.get(row.exercise_id, []),
            await self._deleted_name(),
        )

    async def remove_routine_exercise(self, routine_exercise_id: str) -> None:
        """Remove an exercise from its routine."""
        result = await self._scope.session.execute(
            delete(TrainingRoutineExercise)
            .where(TrainingRoutineExercise.id == routine_exercise_id)
            .returning(TrainingRoutineExercise.id)
        )
        if result.first() is None:
            raise NotFoundError(_ROUTINE_EXERCISE_NOT_FOUND)

    async def reorder_routine_exercises(
        self, routine_id: str, routine_exercise_ids: Sequence[str]
    ) -> Routine:
        """Put the exercises of a routine in the given order."""
        routine = await self._routine_row(routine_id)
        rows = await self._routine_exercise_rows([routine_id])
        _check_order((row.id for row in rows), routine_exercise_ids)
        by_id = {row.id: row for row in rows}
        for position, item_id in enumerate(routine_exercise_ids):
            by_id[item_id].position = position
        await self._scope.session.flush()
        return await self._routine_dto(routine)

    async def remove_exercise_from_routines(self, exercise_id: str) -> int:
        """Remove a (deleted) exercise from every routine; logged sets stay. Returns the number removed."""
        result = await self._scope.session.execute(
            delete(TrainingRoutineExercise)
            .where(TrainingRoutineExercise.exercise_id == exercise_id)
            .returning(TrainingRoutineExercise.id)
        )
        return len(result.all())

    # Volume -------------------------------------------------------------------------------------------
    async def _planned(self, routines: Sequence[Routine]) -> list[PlannedExercise]:
        items = [item for routine in routines for item in routine.exercises]
        exercises = await self._exercises(item.exercise_id for item in items)
        recent = await self._recent_performances([item.exercise_id for item in items], count=1)
        planned: list[PlannedExercise] = []
        for item in items:
            exercise = exercises.get(item.exercise_id)
            if exercise is None:
                continue
            last = recent.get(item.exercise_id, [[]])[0]
            working = [(set_.weight_kg, set_.reps) for set_ in last if not set_.warmup and set_.reps > 0]
            planned.append(
                PlannedExercise(
                    primary=exercise.primary_group,
                    secondary=exercise.secondary_groups,
                    sets=item.target_sets,
                    tonnage_kg=planned_tonnage(item.target_sets, working),
                )
            )
        return planned

    async def plan_volume(self, plan_id: str | None = None) -> VolumeAnalysis | None:
        """Return the planned weekly volume of a plan (every routine once a week) with the sets done this week."""
        plan = await self.get_plan(plan_id) if plan_id is not None else await self.active_plan()
        if plan is None:
            return None
        planned = {item.group: item for item in group_volume(await self._planned(plan.routines))}
        done = {item.group: item.sets for item in (await self.weekly_stats(1))[0].groups}
        groups = [
            planned.get(group) or GroupVolume(group, 0.0, 0.0)
            for group in MUSCLE_GROUPS
            if group in planned or group in done
        ]
        return VolumeAnalysis(
            per="week",
            min_sets=WEEK_MIN_SETS,
            max_sets=WEEK_MAX_SETS,
            groups=[
                MuscleVolume(
                    group=item.group,
                    sets=item.sets,
                    tonnage_kg=item.tonnage_kg,
                    rating=rate_week(item.group, item.sets),
                    region=MUSCLE_GROUP_REGION[item.group],
                    done_sets=done.get(item.group, 0.0),
                    done_rating=rate_week(item.group, done.get(item.group, 0.0)),
                    min_sets=VOLUME_LIMITS[item.group][0],
                    max_sets=VOLUME_LIMITS[item.group][1],
                )
                for item in groups
            ],
        )

    async def routine_volume(self, routine_id: str) -> VolumeAnalysis:
        """Return the planned volume of one session of a routine."""
        routine = await self.get_routine(routine_id)
        groups = group_volume(await self._planned([routine]))
        return VolumeAnalysis(
            per="session",
            max_sets=SESSION_MAX_SETS,
            groups=[
                MuscleVolume(
                    group=item.group,
                    sets=item.sets,
                    tonnage_kg=item.tonnage_kg,
                    rating=rate_session(item.sets),
                    region=MUSCLE_GROUP_REGION[item.group],
                    max_sets=SESSION_MAX_SETS,
                )
                for item in groups
            ],
        )

    # Statistics ---------------------------------------------------------------------------------------
    async def _counted_sets(
        self, exercise_id: str | None = None, start: date | None = None
    ) -> list[tuple[TrainingSet, TrainingWorkout]]:
        """Counted (done) sets with their workout, oldest workout first."""
        query = (
            select(TrainingSet, TrainingWorkout)
            .join(TrainingWorkout, TrainingWorkout.id == TrainingSet.workout_id)
            .where(TrainingSet.done.is_(True))
            .order_by(TrainingWorkout.started_at, TrainingSet.position, TrainingSet.set_index)
        )
        if exercise_id is not None:
            query = query.where(TrainingSet.exercise_id == exercise_id)
        if start is not None:
            query = query.where(TrainingWorkout.day >= start)
        return [(row[0], row[1]) for row in (await self._scope.session.execute(query)).all()]

    async def trained_exercises(self) -> list[TrainedExercise]:
        """Return the exercises with counted sets, most recently trained first."""
        rows = (
            await self._scope.session.execute(
                select(
                    TrainingSet.exercise_id,
                    func.count(func.distinct(TrainingSet.workout_id)),
                    func.max(TrainingWorkout.day),
                )
                .join(TrainingWorkout, TrainingWorkout.id == TrainingSet.workout_id)
                .where(TrainingSet.done.is_(True))
                .group_by(TrainingSet.exercise_id)
                .order_by(func.max(TrainingWorkout.started_at).desc())
            )
        ).all()
        exercises = await self._exercises(row[0] for row in rows)
        deleted_name = await self._deleted_name()
        return [
            TrainedExercise(
                exercise_id=exercise_id,
                exercise_name=exercises[exercise_id].name if exercise_id in exercises else deleted_name,
                sessions=sessions,
                last_day=last_day,
            )
            for exercise_id, sessions, last_day in rows
        ]

    async def exercise_stats(self, exercise_id: str) -> ExerciseStats:
        """Return the history and personal records of an exercise."""
        exercise = await self._scope.service(ExerciseService).get(exercise_id)
        by_workout: dict[str, tuple[TrainingWorkout, list[SetPlan]]] = {}
        for item, workout in await self._counted_sets(exercise_id=exercise.id):
            by_workout.setdefault(workout.id, (workout, []))[1].append(
                SetPlan(item.weight_kg, item.reps, item.warmup)
            )
        points: list[ExercisePoint] = []
        for workout, sets in by_workout.values():
            point = session_point(sets)
            if point is not None:
                points.append(
                    ExercisePoint(
                        workout_id=workout.id,
                        day=workout.day,
                        best_weight_kg=point.best_weight_kg,
                        best_reps=point.best_reps,
                        estimated_1rm_kg=point.estimated_1rm_kg,
                        volume_kg=point.volume_kg,
                    )
                )

        def record(value: Callable[[ExercisePoint], float]) -> PersonalRecord | None:
            best = max(points, key=value, default=None)  # the first (oldest) of equal values wins
            if best is None or value(best) <= 0:
                return None
            return PersonalRecord(value=value(best), day=best.day, workout_id=best.workout_id)

        return ExerciseStats(
            exercise_id=exercise.id,
            exercise_name=exercise.name,
            points=points,
            best_1rm=record(lambda point: point.estimated_1rm_kg),
            best_volume=record(lambda point: point.volume_kg),
            heaviest=record(lambda point: point.best_weight_kg),
        )

    async def weekly_stats(self, weeks: int = 12) -> list[WeekStats]:
        """Return tonnage, workouts and sets per muscle group of the last ``weeks`` weeks, oldest first."""
        starts = week_starts(self._scope.today(), weeks)
        rows = await self._counted_sets(start=starts[0])
        exercises = await self._exercises({item.exercise_id for item, _ in rows})
        per_week: dict[date, dict[tuple[str, str], list[SetPlan]]] = {start: {} for start in starts}
        workouts: dict[date, set[str]] = {start: set() for start in starts}
        for item, workout in rows:
            start = week_start(workout.day)
            if start not in per_week:
                continue
            workouts[start].add(workout.id)
            per_week[start].setdefault((workout.id, item.exercise_id), []).append(
                SetPlan(item.weight_kg, item.reps, item.warmup)
            )
        result: list[WeekStats] = []
        for start in starts:
            blocks = per_week[start]
            done: list[PlannedExercise] = []
            for (_, exercise_id), sets in blocks.items():
                exercise = exercises.get(exercise_id)
                count = (
                    sum(
                        counts_as_working_set(item.weight_kg, item.reps, item.warmup, exercise.equipment)
                        for item in sets
                    )
                    if exercise is not None
                    else 0
                )
                if exercise is not None and count > 0:
                    done.append(
                        PlannedExercise(
                            exercise.primary_group, exercise.secondary_groups, count, tonnage(sets)
                        )
                    )
            result.append(
                WeekStats(
                    week_start=start,
                    workouts=len(workouts[start]),
                    tonnage_kg=round(sum(tonnage(sets) for sets in blocks.values()), 1),
                    groups=[GroupSets(group=item.group, sets=item.sets) for item in group_volume(done)],
                )
            )
        return result

    # Rotation and history ---------------------------------------------------------------------------
    async def next_routine(self, plan_id: str | None = None) -> Routine | None:
        """Return the routine to train next in the plan (default: the active plan)."""
        plan = await self.get_plan(plan_id) if plan_id is not None else await self.active_plan()
        if plan is None or plan.next_routine_id is None:
            return None
        return next(routine for routine in plan.routines if routine.id == plan.next_routine_id)

    async def recent_exercise_ids(self, limit: int = 20) -> list[str]:
        """Return the exercises used most recently (logged sets and routine entries), newest first."""
        logged = (
            await self._scope.session.execute(
                select(TrainingSet.exercise_id, func.max(TrainingSet.created_at).label("used"))
                .group_by(TrainingSet.exercise_id)
                .order_by(func.max(TrainingSet.created_at).desc())
                .limit(limit)
            )
        ).all()
        planned = (
            await self._scope.session.execute(
                select(
                    TrainingRoutineExercise.exercise_id,
                    func.max(TrainingRoutineExercise.created_at).label("used"),
                )
                .group_by(TrainingRoutineExercise.exercise_id)
                .order_by(func.max(TrainingRoutineExercise.created_at).desc())
                .limit(limit)
            )
        ).all()
        latest: dict[str, datetime] = {}
        for exercise_id, used in [*logged, *planned]:
            if exercise_id not in latest or used > latest[exercise_id]:
                latest[exercise_id] = used
        ordered = sorted(latest.items(), key=lambda item: item[1], reverse=True)
        return [exercise_id for exercise_id, _ in ordered[:limit]]

    # Workouts ---------------------------------------------------------------------------------------
    async def _workout_row(self, workout_id: str) -> TrainingWorkout:
        row = await self._scope.session.get(TrainingWorkout, workout_id)
        if row is None:
            raise NotFoundError(_WORKOUT_NOT_FOUND)
        return row

    async def _set_row(self, set_id: str) -> TrainingSet:
        row = await self._scope.session.get(TrainingSet, set_id)
        if row is None:
            raise NotFoundError(_SET_NOT_FOUND)
        return row

    async def _set_rows(self, workout_ids: Sequence[str]) -> list[TrainingSet]:
        if not workout_ids:
            return []
        query = (
            select(TrainingSet)
            .where(TrainingSet.workout_id.in_(workout_ids))
            .order_by(TrainingSet.position, TrainingSet.set_index, TrainingSet.created_at)
        )
        return list((await self._scope.session.scalars(query)).all())

    async def _last_performances(
        self, exercise_ids: Sequence[str], before: datetime
    ) -> dict[str, LastPerformance]:
        """Completed sets per exercise in the most recent workout started before ``before``."""
        if not exercise_ids:
            return {}
        latest = (
            await self._scope.session.execute(
                select(TrainingSet.exercise_id, TrainingWorkout.id, TrainingWorkout.day)
                .join(TrainingWorkout, TrainingWorkout.id == TrainingSet.workout_id)
                .where(
                    TrainingSet.exercise_id.in_(list(exercise_ids)),
                    TrainingSet.done.is_(True),
                    TrainingWorkout.started_at < before,
                )
                .ext(distinct_on(TrainingSet.exercise_id))
                .order_by(TrainingSet.exercise_id, TrainingWorkout.started_at.desc())
            )
        ).all()
        workouts = {exercise_id: (workout_id, day) for exercise_id, workout_id, day in latest}
        rows = await self._set_rows(list({workout_id for workout_id, _ in workouts.values()}))
        language = await self._scope.language()
        result: dict[str, LastPerformance] = {}
        for exercise_id, (workout_id, day) in workouts.items():
            sets = [
                SetValues(weight_kg=row.weight_kg, reps=row.reps, warmup=row.warmup)
                for row in rows
                if row.workout_id == workout_id and row.exercise_id == exercise_id and row.done
            ]
            result[exercise_id] = LastPerformance(
                workout_id=workout_id, day=day, sets=sets, summary=summarize_sets(_plans(sets), language)
            )
        return result

    async def _recent_performances(
        self, exercise_ids: Sequence[str], before: datetime | None = None, count: int = 2
    ) -> dict[str, list[list[SetPlan]]]:
        """The completed sets of the latest ``count`` workouts per exercise (newest first), started before ``before``."""
        if not exercise_ids:
            return {}
        pairs = (
            select(
                TrainingSet.exercise_id.label("exercise_id"),
                TrainingWorkout.id.label("workout_id"),
                TrainingWorkout.started_at.label("started_at"),
            )
            .join(TrainingWorkout, TrainingWorkout.id == TrainingSet.workout_id)
            .where(TrainingSet.exercise_id.in_(list(exercise_ids)), TrainingSet.done.is_(True))
            .distinct()
        )
        if before is not None:
            pairs = pairs.where(TrainingWorkout.started_at < before)
        pairs_sub = pairs.subquery()
        ranked = select(
            pairs_sub.c.exercise_id,
            pairs_sub.c.workout_id,
            func.row_number()
            .over(partition_by=pairs_sub.c.exercise_id, order_by=pairs_sub.c.started_at.desc())
            .label("rank"),
        ).subquery()
        latest = (
            await self._scope.session.execute(
                select(ranked.c.exercise_id, ranked.c.workout_id)
                .where(ranked.c.rank <= count)
                .order_by(ranked.c.exercise_id, ranked.c.rank)
            )
        ).all()
        rows = await self._set_rows(list({workout_id for _, workout_id in latest}))
        result: dict[str, list[list[SetPlan]]] = {}
        for exercise_id, workout_id in latest:
            result.setdefault(exercise_id, []).append(
                [
                    SetPlan(row.weight_kg, row.reps, row.warmup)
                    for row in rows
                    if row.workout_id == workout_id and row.exercise_id == exercise_id and row.done
                ]
            )
        return result

    async def _workout_dto(self, row: TrainingWorkout) -> Workout:
        blocks: dict[int, list[TrainingSet]] = {}
        for item in await self._set_rows([row.id]):
            blocks.setdefault(item.position, []).append(item)
        exercise_ids = [items[0].exercise_id for items in blocks.values()]
        exercises = await self._exercises(exercise_ids)
        targets: dict[str, TrainingRoutineExercise] = {}
        if row.routine_id is not None:
            for target in reversed(await self._routine_exercise_rows([row.routine_id])):
                targets[target.exercise_id] = target  # the first entry of an exercise wins
        last = await self._last_performances(exercise_ids, row.started_at)
        recent = await self._recent_performances(exercise_ids, row.started_at)
        deleted_name = await self._deleted_name()
        result: list[WorkoutExercise] = []
        for position, items in sorted(blocks.items()):
            exercise_id = items[0].exercise_id
            exercise = exercises.get(exercise_id)
            target = targets.get(exercise_id)
            result.append(
                WorkoutExercise(
                    exercise_id=exercise_id,
                    exercise_name=exercise.name if exercise is not None else deleted_name,
                    primary_group=exercise.primary_group if exercise is not None else None,
                    kind=exercise.kind if exercise is not None else None,
                    position=position,
                    target_sets=target.target_sets if target is not None else None,
                    rep_min=target.rep_min if target is not None else None,
                    rep_max=target.rep_max if target is not None else None,
                    rir=target.rir if target is not None else None,
                    rest_s=target.rest_s if target is not None else None,
                    sets=[_set_dto(item) for item in items],
                    last=last.get(exercise_id),
                    progression=_progression(
                        recent.get(exercise_id, []),
                        target.rep_max if target is not None else None,
                        target.weight_step_kg if target is not None else None,
                    ),
                )
            )
        return Workout(
            id=row.id,
            routine_id=row.routine_id,
            plan_id=row.plan_id,
            name=row.name,
            day=row.day,
            started_at=row.started_at,
            finished_at=row.finished_at,
            note=row.note,
            exercises=result,
        )

    async def start_workout(self, data: WorkoutStart) -> Workout:
        """Start a workout from a routine (default: the next one of the active plan) or empty."""
        await self._finish_stale_workouts()
        routine: Routine | None = None
        if data.routine_id is not None:
            routine = await self.get_routine(data.routine_id)
        elif not data.free:
            routine = await self.next_routine()
        now = self._scope.clock.now()
        row = TrainingWorkout(
            routine_id=routine.id if routine is not None else None,
            plan_id=routine.plan_id if routine is not None else None,
            name=routine.name if routine is not None else FREE_WORKOUT_TEXT.get(await self._scope.language()),
            day=self._scope.today(),
            started_at=now,
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        if routine is not None:
            last = await self._last_performances([item.exercise_id for item in routine.exercises], now)
            for position, item in enumerate(routine.exercises):
                previous = last.get(item.exercise_id)
                history = _plans(previous.sets) if previous is not None else []
                for index, planned in enumerate(prefill_sets(history, item.target_sets, item.rep_min)):
                    self._scope.session.add(
                        TrainingSet(
                            workout_id=row.id,
                            exercise_id=item.exercise_id,
                            position=position,
                            set_index=index,
                            weight_kg=planned.weight_kg,
                            reps=planned.reps,
                            done=False,
                            warmup=planned.warmup,
                        )
                    )
            await self._scope.session.flush()
        return await self._workout_dto(row)

    async def open_workout(self) -> Workout | None:
        """Return the most recently started unfinished workout (workouts of earlier days are finished first)."""
        await self._finish_stale_workouts()
        query = (
            select(TrainingWorkout)
            .where(TrainingWorkout.finished_at.is_(None))
            .order_by(TrainingWorkout.started_at.desc())
            .limit(1)
        )
        row = (await self._scope.session.scalars(query)).first()
        return await self._workout_dto(row) if row is not None else None

    async def get_workout(self, workout_id: str) -> Workout:
        """Return one workout with its sets and the last performance per exercise."""
        return await self._workout_dto(await self._workout_row(workout_id))

    async def list_workouts(
        self, start: date | None = None, end: date | None = None, limit: int = 50
    ) -> list[WorkoutSummary]:
        """Return workouts between ``start`` and ``end`` (inclusive), newest first."""
        await self._finish_stale_workouts()
        query = select(TrainingWorkout).order_by(TrainingWorkout.started_at.desc()).limit(limit)
        if start is not None:
            query = query.where(TrainingWorkout.day >= start)
        if end is not None:
            query = query.where(TrainingWorkout.day <= end)
        workouts = list((await self._scope.session.scalars(query)).all())
        sets = await self._set_rows([row.id for row in workouts])
        result: list[WorkoutSummary] = []
        for row in workouts:
            own = [item for item in sets if item.workout_id == row.id]
            result.append(
                WorkoutSummary(
                    id=row.id,
                    name=row.name,
                    day=row.day,
                    started_at=row.started_at,
                    finished_at=row.finished_at,
                    exercise_count=len({item.position for item in own}),
                    done_sets=sum(1 for item in own if item.done and not item.warmup),
                )
            )
        return result

    async def update_workout(self, workout_id: str, data: WorkoutUpdate) -> Workout:
        """Rename a workout, change its note or its day."""
        row = await self._workout_row(workout_id)
        if data.name is not None:
            row.name = _clean(data.name)
        if "note" in data.model_fields_set:
            row.note = data.note
        if data.day is not None:
            row.day = data.day
        await self._scope.session.flush()
        await self._changed(row)
        return await self._workout_dto(row)

    async def finish_workout(self, workout_id: str) -> Workout:
        """Finish a workout and publish ``training.workout_finished`` (only the first time).

        Every set with repetitions counts as performed: the user deletes sets they skipped instead of ticking off
        the ones they did.
        """
        row = await self._workout_row(workout_id)
        await self._finish(row)
        return await self._workout_dto(row)

    async def _finish(self, row: TrainingWorkout) -> None:
        """Mark the sets with repetitions as done, set ``finished_at`` and publish the event (once)."""
        if row.finished_at is not None:
            return
        await self._scope.session.execute(
            update(TrainingSet)
            .where(TrainingSet.workout_id == row.id, TrainingSet.reps > 0)
            .values(done=True)
            .execution_options(synchronize_session="fetch")
        )
        row.finished_at = self._scope.clock.now()
        await self._scope.session.flush()
        await self._scope.bus.publish(WorkoutFinished(workout_id=row.id, day=row.day))

    async def _finish_stale_workouts(self) -> None:
        """Finish the workouts left open on an earlier day, so every day starts without an open workout."""
        query = select(TrainingWorkout).where(
            TrainingWorkout.finished_at.is_(None), TrainingWorkout.day < self._scope.today()
        )
        for row in (await self._scope.session.scalars(query)).all():
            await self._finish(row)

    async def delete_workout(self, workout_id: str) -> None:
        """Delete a workout with its sets and publish ``training.workout_deleted``."""
        result = await self._scope.session.execute(
            delete(TrainingWorkout)
            .where(TrainingWorkout.id == workout_id)
            .returning(TrainingWorkout.id, TrainingWorkout.day)
        )
        deleted = result.first()
        if deleted is None:
            raise NotFoundError(_WORKOUT_NOT_FOUND)
        await self._scope.bus.publish(WorkoutDeleted(workout_id=deleted.id, day=deleted.day))

    async def _changed(self, row: TrainingWorkout) -> None:
        """Publish ``training.workout_updated`` if a finished workout changed (open ones count when finished)."""
        if row.finished_at is not None:
            await self._scope.bus.publish(WorkoutUpdated(workout_id=row.id, day=row.day))

    async def _set_changed(self, workout_id: str) -> None:
        await self._changed(await self._workout_row(workout_id))

    async def add_set(self, workout_id: str, data: SetIn) -> WorkoutSet:
        """Append a set to an exercise of the workout (or add the exercise at the end)."""
        workout = await self._workout_row(workout_id)
        sets = await self._set_rows([workout.id])
        own = [item for item in sets if item.exercise_id == data.exercise_id]
        previous: SetPlan | None = None
        if own:
            position = own[0].position
            block = [item for item in sets if item.position == position]
            previous = SetPlan(block[-1].weight_kg, block[-1].reps)
            index = max(item.set_index for item in block) + 1
        else:
            exercise = await self._scope.service(ExerciseService).get(data.exercise_id)
            position = max((item.position for item in sets), default=-1) + 1
            index = 0
            last = (await self._last_performances([exercise.id], workout.started_at)).get(exercise.id)
            working = [item for item in last.sets if not item.warmup] if last is not None else []
            if working:
                previous = SetPlan(working[0].weight_kg, working[0].reps)
        row = TrainingSet(
            workout_id=workout.id,
            exercise_id=data.exercise_id,
            position=position,
            set_index=index,
            weight_kg=round(data.weight_kg, 2)
            if data.weight_kg is not None
            else (previous.weight_kg if previous else 0.0),
            reps=data.reps if data.reps is not None else (previous.reps if previous else DEFAULT_REPS),
            done=data.done,
            warmup=data.warmup,
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        await self._changed(workout)
        return _set_dto(row)

    async def update_set(self, set_id: str, data: SetUpdate) -> WorkoutSet:
        """Change weight, repetitions, done or warm-up of a set."""
        row = await self._set_row(set_id)
        if data.weight_kg is not None:
            row.weight_kg = round(data.weight_kg, 2)
        if data.reps is not None:
            row.reps = data.reps
        if data.done is not None:
            row.done = data.done
        if data.warmup is not None:
            row.warmup = data.warmup
        await self._scope.session.flush()
        await self._set_changed(row.workout_id)
        return _set_dto(row)

    async def delete_set(self, set_id: str) -> None:
        """Delete a set."""
        result = await self._scope.session.execute(
            delete(TrainingSet).where(TrainingSet.id == set_id).returning(TrainingSet.workout_id)
        )
        deleted = result.first()
        if deleted is None:
            raise NotFoundError(_SET_NOT_FOUND)
        await self._set_changed(deleted.workout_id)
