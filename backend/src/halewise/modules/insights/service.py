# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.insights.ports.InsightService`.

Every source is optional: a disabled module (``scope.has_service``) simply leaves its part empty. Weeks always run
from Monday to Sunday.
"""

from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import date, timedelta

from halewise.core.errors import NotFoundError
from halewise.core.i18n import Language, decimal, tr
from halewise.core.runtime import Scope
from halewise.modules.body.ports import BodyService, TrendPoint
from halewise.modules.exercises.ports import (
    MUSCLE_GROUP_REGION,
    MUSCLE_GROUPS,
    SECONDARY_GROUP_WEIGHT,
    VOLUME_LIMITS,
    ExerciseService,
    MuscleGroup,
    body_region_label,
    counts_as_working_set,
    muscle_group_label,
)
from halewise.modules.insights.ports import (
    MAX_STATS_DAYS,
    VOLUME_HIGH_SETS,
    VOLUME_LOW_SETS,
    BodyStats,
    Dashboard,
    ExerciseProgress,
    ExerciseRecord,
    ExerciseTrend,
    MacroBalance,
    MacroTargets,
    MuscleVolume,
    NutritionDay,
    NutritionStats,
    RecordKind,
    RelationStats,
    RoutineRef,
    Today,
    TopFood,
    WeekNutrition,
    WeekReview,
    WeekTraining,
    WeightPoint,
    WorkoutRef,
)
from halewise.modules.insights.stats import (
    body_days,
    body_fat_change,
    body_weeks,
    macro_split,
    maintenance_of,
    micro_averages,
    monday_of,
    nutrition_days,
    nutrition_weeks,
    photo_assessment,
    protein_reached,
    relation_days,
    relation_weeks,
    resolve_range,
    weight_change,
)
from halewise.modules.nutrition.ports import DEFAULT_BUDGET, DayTotals, NutritionService
from halewise.modules.training.ports import ExercisePoint, TrainingService, Workout

TREND_TOLERANCE = 0.01
"""Relative change of the estimated 1RM (then of the volume) that still counts as "flat" (as in ``training``)."""

WEIGHT_LOOKBACK_DAYS = 28
"""How far before the previous week a start point for the trend weight is searched."""

TOP_FOODS = 10
"""How many of the most often logged foods the nutrition statistics list."""

RECORD_KINDS: tuple[tuple[RecordKind, Callable[[ExercisePoint], float]], ...] = (
    ("estimated_1rm", lambda point: point.estimated_1rm_kg),
    ("volume", lambda point: point.volume_kg),
    ("heaviest", lambda point: point.best_weight_kg),
)


def volume_status(sets: float, group: MuscleGroup | None = None) -> str:
    """Return the traffic light of a weekly set count (limits of the group, default 10–20)."""
    low, high = VOLUME_LIMITS[group] if group is not None else (VOLUME_LOW_SETS, VOLUME_HIGH_SETS)
    if sets < low:
        return "low"
    if sets > high:
        return "high"
    return "ok"


def _compare(latest: float, previous: float) -> ExerciseTrend:
    larger = max(latest, previous)
    if larger <= 0:
        return "flat"
    change = (latest - previous) / larger  # relative to the larger value: symmetric in both directions
    if change > TREND_TOLERANCE:
        return "up"
    if change < -TREND_TOLERANCE:
        return "down"
    return "flat"


def exercise_trend(latest: ExercisePoint, previous: ExercisePoint) -> ExerciseTrend:
    """Compare two sessions of an exercise: the estimated 1RM decides, within the tolerance the volume."""
    by_strength = _compare(latest.estimated_1rm_kg, previous.estimated_1rm_kg)
    if by_strength != "flat":
        return by_strength
    return _compare(latest.volume_kg, previous.volume_kg)


def week_records(
    exercise_id: str, name: str, before: Sequence[ExercisePoint], week: Sequence[ExercisePoint]
) -> list[ExerciseRecord]:
    """Return the records of the week: its best value beats every earlier session (a first session sets none)."""
    records: list[ExerciseRecord] = []
    if not before or not week:
        return records
    for kind, value in RECORD_KINDS:
        previous = max(value(point) for point in before)
        best = max(week, key=value)  # the first (oldest) of equal values wins
        if value(best) > previous and value(best) > 0:
            records.append(
                ExerciseRecord(
                    exercise_id=exercise_id,
                    exercise_name=name,
                    kind=kind,
                    value=round(value(best), 1),
                    previous=round(previous, 1),
                    day=best.day,
                )
            )
    return records


def _nutrition_day(day: DayTotals) -> NutritionDay:
    totals = day.totals
    return NutritionDay(
        day=day.day,
        kcal=round(totals.get("kcal", 0.0)),
        protein=round(totals.get("protein", 0.0), 1),
        carbs=round(totals.get("carbs", 0.0), 1),
        fat=round(totals.get("fat", 0.0), 1),
    )


def _average(values: Sequence[float], digits: int) -> float | None:
    return round(sum(values) / len(values), digits) if values else None


def _day(value: date, language: Language) -> str:
    """Format a day: ``13.11.`` in German, ISO ``2026-11-13`` in English."""
    return f"{value:%d.%m.}" if language == "de" else value.isoformat()


class InsightServiceImpl:
    """Aggregates training, nutrition and body weight."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    async def today(self) -> Today:
        """Return the start page data for today."""
        day = self._scope.today()
        today = Today(
            day=day,
            kcal=MacroBalance(eaten=0, budget=DEFAULT_BUDGET.kcal),
            protein=MacroBalance(eaten=0, budget=DEFAULT_BUDGET.protein),
            carbs=MacroBalance(eaten=0, budget=DEFAULT_BUDGET.carbs),
            fat=MacroBalance(eaten=0, budget=DEFAULT_BUDGET.fat),
        )
        if self._scope.has_service(NutritionService):
            summary = await self._scope.service(NutritionService).get_day(day)
            for name in ("kcal", "protein", "carbs", "fat"):
                setattr(
                    today,
                    name,
                    MacroBalance(
                        eaten=round(summary.totals.get(name, 0.0), 1), budget=getattr(summary.budget, name)
                    ),
                )
        if self._scope.has_service(TrainingService):
            training = self._scope.service(TrainingService)
            routine = await training.next_routine()
            if routine is not None:
                plan = await training.active_plan()
                today.next_routine = RoutineRef(
                    id=routine.id, name=routine.name, plan_name=plan.name if plan is not None else None
                )
            open_workout = await training.open_workout()
            if open_workout is not None:
                today.open_workout = WorkoutRef(
                    id=open_workout.id, name=open_workout.name, day=open_workout.day
                )
            finished = [
                item for item in await training.list_workouts(limit=10) if item.finished_at is not None
            ]
            if finished:
                today.last_workout = WorkoutRef(id=finished[0].id, name=finished[0].name, day=finished[0].day)
        if self._scope.has_service(BodyService):
            points = await self._scope.service(BodyService).trend(day - timedelta(days=30), day)
            if points:
                today.trend_kg = points[-1].trend_kg
                week_ago = [point for point in points if point.day <= day - timedelta(days=7)]
                if week_ago:
                    today.trend_change_week_kg = round(points[-1].trend_kg - week_ago[-1].trend_kg, 2)
        return today

    async def dashboard(self) -> Dashboard:
        """Return the dashboard data."""
        today = await self.today()
        day = today.day
        start = monday_of(day)  # this week, Monday to today
        workouts = await self._finished_workouts(start, day)
        nutrition: list[NutritionDay] = []
        if self._scope.has_service(NutritionService):
            nutrition = [
                _nutrition_day(item)
                for item in await self._scope.service(NutritionService).get_range(start, day)
            ]
        weight: list[WeightPoint] = []
        if self._scope.has_service(BodyService):
            weight = [
                WeightPoint(day=point.day, scale_kg=point.scale_kg, trend_kg=point.trend_kg)
                for point in await self._scope.service(BodyService).trend(day - timedelta(days=29), day)
            ]
        return Dashboard(
            today=today,
            volume=await self._muscle_volume(workouts),
            workouts_week=len(workouts),
            nutrition=nutrition,
            kcal_budget=today.kcal.budget,
            weight=weight,
        )

    async def week_review(self, week_start: date | None = None) -> WeekReview:
        """Return the numbers of one week, Monday to Sunday (default: the current week)."""
        today = self._scope.today()
        start = monday_of(week_start or today)
        end = start + timedelta(days=6)
        elapsed = min(7, max(0, (today - start).days + 1))
        review = WeekReview(
            week_start=start, week_end=end, iso_week=start.isocalendar().week, days_elapsed=elapsed
        )
        if self._scope.has_service(TrainingService):
            review.training = await self._week_training(start, end)
        if self._scope.has_service(NutritionService):
            review.nutrition = await self._week_nutrition(start, elapsed)
        if self._scope.has_service(BodyService):
            await self._week_body(review, start, end)
        return review

    async def _finished_workouts(self, start: date, end: date) -> list[Workout]:
        """Finished workouts between ``start`` and ``end`` (inclusive); empty without ``training``."""
        if not self._scope.has_service(TrainingService):
            return []
        training = self._scope.service(TrainingService)
        summaries = [item for item in await training.list_workouts(start, end, limit=100) if item.finished_at]
        return [await training.get_workout(summary.id) for summary in summaries]

    async def _muscle_volume(self, workouts: Sequence[Workout]) -> list[MuscleVolume]:
        """Working sets per muscle group of ``workouts`` (secondary groups count half), all groups."""
        sets: dict[str, float] = defaultdict(float)
        ids = list({exercise.exercise_id for workout in workouts for exercise in workout.exercises})
        if ids and self._scope.has_service(ExerciseService):
            exercises = {item.id: item for item in await self._scope.service(ExerciseService).by_ids(ids)}
            for workout in workouts:
                for block in workout.exercises:
                    exercise = exercises.get(block.exercise_id)
                    if exercise is None:
                        continue
                    count = sum(
                        item.done
                        and counts_as_working_set(item.weight_kg, item.reps, item.warmup, exercise.equipment)
                        for item in block.sets
                    )
                    if not count:
                        continue
                    sets[exercise.primary_group] += count
                    for group in exercise.secondary_groups:
                        if group != exercise.primary_group:
                            sets[group] += count * SECONDARY_GROUP_WEIGHT
        lang = await self._scope.language()
        return [
            MuscleVolume(
                group=group,
                label=muscle_group_label(group, lang),
                sets=sets[group],
                status=volume_status(sets[group], group),
                region=MUSCLE_GROUP_REGION[group],
                region_label=body_region_label(MUSCLE_GROUP_REGION[group], lang),
                min_sets=VOLUME_LIMITS[group][0],
                max_sets=VOLUME_LIMITS[group][1],
            )
            for group in MUSCLE_GROUPS
        ]

    async def _week_training(self, start: date, end: date) -> WeekTraining:
        training = self._scope.service(TrainingService)
        workouts = await self._finished_workouts(start, end)
        plan = await training.active_plan()
        records: list[ExerciseRecord] = []
        progress: list[ExerciseProgress] = []
        for exercise_id in sorted({block.exercise_id for workout in workouts for block in workout.exercises}):
            try:
                stats = await training.exercise_stats(exercise_id)
            except NotFoundError:  # deleted from the library meanwhile
                continue
            points = sorted(stats.points, key=lambda point: point.day)
            week = [point for point in points if start <= point.day <= end]
            if not week:
                continue
            before = [point for point in points if point.day < start]
            best = max(week, key=lambda point: (point.estimated_1rm_kg, point.volume_kg))
            previous = before[-1] if before else None
            progress.append(
                ExerciseProgress(
                    exercise_id=exercise_id,
                    exercise_name=stats.exercise_name,
                    sessions=len(week),
                    trend=exercise_trend(best, previous) if previous is not None else None,
                    estimated_1rm_kg=round(best.estimated_1rm_kg, 1),
                    previous_1rm_kg=round(previous.estimated_1rm_kg, 1) if previous is not None else None,
                )
            )
            records += week_records(exercise_id, stats.exercise_name, before, week)
        return WeekTraining(
            workouts=len(workouts),
            planned=len(plan.routines) if plan is not None else None,
            volume=await self._muscle_volume(workouts),
            records=records,
            exercises=sorted(progress, key=lambda item: item.exercise_name.lower()),
        )

    async def _week_nutrition(self, start: date, elapsed: int) -> WeekNutrition:
        service = self._scope.service(NutritionService)
        budget = await service.get_budget()
        totals = await service.get_range(start, start + timedelta(days=elapsed - 1)) if elapsed else []
        days = [_nutrition_day(item) for item in totals]
        logged = [day for day, item in zip(days, totals, strict=True) if item.entry_count > 0]
        protein_days = sum(protein_reached(item) for item in totals)
        return WeekNutrition(
            days_logged=len(logged),
            protein_goal_days=protein_days,
            avg_kcal=_average([day.kcal for day in logged], 0),
            avg_protein=_average([day.protein for day in logged], 1),
            avg_carbs=_average([day.carbs for day in logged], 1),
            avg_fat=_average([day.fat for day in logged], 1),
            budget=MacroTargets(kcal=budget.kcal, protein=budget.protein, carbs=budget.carbs, fat=budget.fat),
            days=days,
        )

    async def _week_body(self, review: WeekReview, start: date, end: date) -> None:
        """Fill weight, body fat and the newest photo assessment up to ``end`` into ``review``."""
        body = self._scope.service(BodyService)
        previous_start = start - timedelta(days=7)
        points = await body.trend(previous_start - timedelta(days=WEIGHT_LOOKBACK_DAYS), end)
        weight = weight_change(points, start, end)
        previous = weight_change(points, previous_start, start - timedelta(days=1))
        weight.previous_change_kg = previous.change_kg
        weight.previous_rate_kg_week = previous.rate_kg_week
        review.weight = weight
        review.body_fat = body_fat_change(points, start, end)
        assessments = await body.list_assessments(None, end)
        review.photo_assessment = photo_assessment(assessments[-1]) if assessments else None

    async def _range_totals(self, start: date | None, end: date) -> list[DayTotals]:
        """Diary totals of the range; without ``start`` from the first logged day of the last two years."""
        if not self._scope.has_service(NutritionService):
            return []
        service = self._scope.service(NutritionService)
        if start is not None:
            return await service.get_range(start, end)
        totals = await service.get_range(end - timedelta(days=MAX_STATS_DAYS - 1), end)
        first = next((index for index, day in enumerate(totals) if day.entry_count > 0), len(totals) - 1)
        return totals[first:]

    async def _trend(self, start: date | None, end: date) -> list[TrendPoint]:
        """Trend points up to ``end``, from ``WEIGHT_LOOKBACK_DAYS`` before the Monday of ``start`` (all without)."""
        if not self._scope.has_service(BodyService):
            return []
        since = monday_of(start) - timedelta(days=WEIGHT_LOOKBACK_DAYS) if start is not None else None
        return await self._scope.service(BodyService).trend(since, end)

    async def nutrition_stats(self, start: date | None = None, end: date | None = None) -> NutritionStats:
        """Return the food diary statistics of a range (``start`` ``None`` = everything, at most two years)."""
        today = self._scope.today()
        start, end = resolve_range(start, end, today)
        totals = await self._range_totals(start, end)
        first = totals[0].day if totals else (start or end)
        logged = [day for day in totals if day.entry_count > 0]
        sums = {
            code: sum(day.totals.get(code, 0.0) for day in logged)
            for code in ("kcal", "protein", "carbs", "fat")
        }
        count = len(logged)
        stats = NutritionStats(
            start=first,
            end=end,
            days_total=(end - first).days + 1,
            days_logged=count,
            protein_goal_days=sum(protein_reached(day) for day in logged),
            avg_kcal=round(sums["kcal"] / count) if count else None,
            avg_kcal_budget=round(sum(day.budget.kcal for day in totals) / len(totals)) if totals else None,
            avg_protein=round(sums["protein"] / count, 1) if count else None,
            avg_carbs=round(sums["carbs"] / count, 1) if count else None,
            avg_fat=round(sums["fat"] / count, 1) if count else None,
            macro_split=macro_split(sums["protein"], sums["carbs"], sums["fat"]),
            days=nutrition_days(totals),
            weeks=nutrition_weeks(totals),
            micros=micro_averages(logged, await self._scope.language()),
            top_foods=[],
        )
        if count:
            stats.protein_goal_rate = round(stats.protein_goal_days / count, 3)
        if self._scope.has_service(NutritionService):
            service = self._scope.service(NutritionService)
            budget = await service.get_budget()
            stats.budget_split = macro_split(budget.protein, budget.carbs, budget.fat)
            usages = await service.frequent_foods(limit=TOP_FOODS, days=(today - first).days + 1)
            stats.top_foods = [
                TopFood(
                    food_id=usage.food.id, name=usage.food.name, brand=usage.food.brand, count=usage.count
                )
                for usage in usages
            ]
        return stats

    async def body_stats(self, start: date | None = None, end: date | None = None) -> BodyStats:
        """Return the weight statistics of a range (``start`` ``None`` = from the first measurement)."""
        start, end = resolve_range(start, end, self._scope.today())
        points = await self._trend(start, end)
        first = start if start is not None else (points[0].day if points else end)
        days = body_days(points, first, end)
        stats = BodyStats(
            start=first,
            end=end,
            measurements=len(days),
            days=days,
            weeks=body_weeks(points, first, end),
            photo_days=[],
        )
        if days:
            stats.start_kg, stats.end_kg = days[0].trend_kg, days[-1].trend_kg
            span = (days[-1].day - days[0].day).days
            if span > 0:
                change = days[-1].trend_kg - days[0].trend_kg
                stats.change_kg = round(change, 2)
                stats.rate_kg_week = round(change / span * 7, 2)
        if self._scope.has_service(BodyService):
            body = self._scope.service(BodyService)
            photos = await body.list_photos(first, end)
            stats.photo_days = sorted({photo.day for photo in photos})
            stats.photo_assessments = [
                photo_assessment(item) for item in await body.list_assessments(first, end)
            ]
        fat = [day.body_fat_trend_pct for day in days if day.body_fat_trend_pct is not None]
        if fat:
            stats.body_fat_start_pct, stats.body_fat_end_pct = fat[0], fat[-1]
            if len(fat) > 1:
                stats.body_fat_change_pct = round(fat[-1] - fat[0], 1)
        return stats

    async def relation_stats(self, start: date | None = None, end: date | None = None) -> RelationStats:
        """Return intake against trend change and the actual maintenance per week of a range."""
        start, end = resolve_range(start, end, self._scope.today())
        totals = await self._range_totals(start, end)
        first = start if start is not None else (totals[0].day if totals else end)
        points = await self._trend(first, end)
        logged = [day for day in totals if day.entry_count > 0]
        avg_kcal = round(sum(day.totals.get("kcal", 0.0) for day in logged) / len(logged)) if logged else None
        change = weight_change(points, first, end)
        trend_days, maintenance = maintenance_of(avg_kcal, len(logged), change)
        return RelationStats(
            start=first,
            end=end,
            days_logged=len(logged),
            maintenance_kcal=maintenance,
            avg_kcal=avg_kcal,
            change_kg=change.change_kg,
            trend_days=trend_days,
            days=relation_days(totals, points),
            weeks=relation_weeks(totals, points, first, end),
        )

    async def context_summary(self) -> str:
        """Return a short summary for the coach's system prompt, in the user's language."""
        lang = await self._scope.language()
        today = await self.today()
        kcal, protein, carbs, fat = today.kcal, today.protein, today.carbs, today.fat
        lines = [
            tr(
                lang,
                f"Eaten today: {kcal.eaten:.0f} of {kcal.budget:.0f} kcal, "
                f"protein {protein.eaten:.0f}/{protein.budget:.0f} g, "
                f"carbs {carbs.eaten:.0f}/{carbs.budget:.0f} g, fat {fat.eaten:.0f}/{fat.budget:.0f} g.",
                f"Heute gegessen: {kcal.eaten:.0f} von {kcal.budget:.0f} kcal, "
                f"Protein {protein.eaten:.0f}/{protein.budget:.0f} g, "
                f"KH {carbs.eaten:.0f}/{carbs.budget:.0f} g, Fett {fat.eaten:.0f}/{fat.budget:.0f} g.",
            )
        ]
        if today.open_workout is not None:
            name, day = today.open_workout.name, _day(today.open_workout.day, lang)
            lines.append(
                tr(lang, f"Open workout: {name} (since {day}).", f"Offenes Training: {name} (seit {day}).")
            )
        if today.next_routine is not None:
            name, plan = today.next_routine.name, today.next_routine.plan_name
            lines.append(
                tr(
                    lang,
                    f'Next routine from plan "{plan}": {name}.',
                    f"Nächste Routine aus Plan „{plan}“: {name}.",
                )
                if plan
                else tr(lang, f"Next routine: {name}.", f"Nächste Routine: {name}.")
            )
        if today.last_workout is not None:
            name, day = today.last_workout.name, _day(today.last_workout.day, lang)
            lines.append(tr(lang, f"Last workout: {name} on {day}.", f"Letztes Training: {name} am {day}."))
        if today.trend_kg is not None:
            change = ""
            if today.trend_change_week_kg is not None:
                sign = "+" if today.trend_change_week_kg > 0 else ""
                kg = f"{sign}{decimal(today.trend_change_week_kg, lang)}"
                change = tr(lang, f", {kg} kg in 7 days", f", {kg} kg in 7 Tagen")
            trend = decimal(today.trend_kg, lang)
            lines.append(tr(lang, f"Trend weight: {trend} kg{change}.", f"Trendgewicht: {trend} kg{change}."))
        return "\n".join(lines)
