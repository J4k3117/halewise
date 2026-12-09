# SPDX-License-Identifier: AGPL-3.0-only

"""Write the planned demo (:mod:`halewise.devtools.demo.plan`) through the modules' service ports.

The seed runs on its own runtime: a :class:`~halewise.core.clock.FrozenClock` that is moved to the time of every
entry (so timestamps, "today" checks and budget periods behave as if the person had used the app every day), and a
scripted language model that answers the photo assessments and weekly reviews with fixed texts in the chosen language. Nothing is
written with SQL into a module's tables; every row goes through the same service a request would use.
"""

import base64
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Final

from halewise.contracts.base import ContractModel
from halewise.core.clock import FrozenClock, SystemClock, local_date
from halewise.core.config import Settings
from halewise.core.i18n import Language
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, Scope, build_runtime
from halewise.devtools.demo import texts
from halewise.devtools.demo.catalog import (
    FOODS,
    PLAN_NAME,
    PLAN_NOTE,
    ROUTINES,
    SAVED_MEALS,
    food_name,
    serving_label,
)
from halewise.devtools.demo.plan import (
    DEFAULT_DAYS,
    DEFAULT_SEED,
    DemoDay,
    PlannedMeal,
    PlannedPhotos,
    PlannedWorkout,
    plan_demo,
    trend_body_fat,
)
from halewise.devtools.demo.silhouette import render_png, scene
from halewise.modules.body.ports import AssessmentIn, BodyService, PhotoIn, WeightIn
from halewise.modules.coach.ports import CoachService
from halewise.modules.exercises.ports import ExerciseService
from halewise.modules.exercises.seed import seed_exercises
from halewise.modules.foods.ports import FoodIn, FoodService, Serving
from halewise.modules.insights.ports import InsightService
from halewise.modules.llm.ports import LLM, ChatMessage, LLMUnavailable
from halewise.modules.nutrition.ports import (
    Budget,
    BudgetUpdate,
    EntryIn,
    LogMealIn,
    MealItemIn,
    NutritionService,
    SavedMealIn,
)
from halewise.modules.settings.ports import SettingsService, UserSettingsPatch
from halewise.modules.training.ports import (
    PlanIn,
    RoutineExerciseIn,
    RoutineIn,
    SetIn,
    SetUpdate,
    TrainingService,
    WorkoutStart,
    WorkoutUpdate,
)

POSES: Final = ("front", "side")


class DatabaseNotEmptyError(RuntimeError):
    """The database already holds weights, diary entries, workouts, plans, meals or photos."""


@dataclass(slots=True)
class DemoSummary:
    """What the seed wrote."""

    first_day: date
    last_day: date
    weights: int = 0
    diary_days: int = 0
    entries: int = 0
    foods: int = 0
    saved_meals: int = 0
    workouts: int = 0
    photos: int = 0
    assessments: int = 0
    reviews: int = 0

    def lines(self) -> list[str]:
        """Human-readable summary."""
        return [
            f"days:         {self.first_day} .. {self.last_day}",
            f"weigh-ins:    {self.weights}",
            f"diary:        {self.entries} entries on {self.diary_days} days ({self.foods} foods, "
            f"{self.saved_meals} saved meals)",
            f"workouts:     {self.workouts}",
            f"photos:       {self.photos} ({self.assessments} assessments)",
            f"reviews:      {self.reviews}",
        ]


class ScriptedLLM:
    """Stands in for the ``LLM`` port during the seed: returns the queued answers in order, nothing else."""

    def __init__(self) -> None:
        self._answers: list[dict[str, Any]] = []

    def expect(self, answer: ContractModel) -> None:
        """Queue the answer of the next :meth:`complete_json` call."""
        self._answers.append(answer.model_dump(mode="json"))

    async def complete_json(
        self, system: str, messages: list[ChatMessage], schema: dict[str, Any], *, role: str = "coach"
    ) -> dict[str, Any]:
        """Return the next queued answer.

        Raises:
            LLMUnavailable: If nothing is queued.
        """
        del system, messages, schema, role
        if not self._answers:
            raise LLMUnavailable("demo seed: no scripted answer queued")
        return self._answers.pop(0)


def demo_runtime(settings: Settings, now: datetime) -> tuple[Runtime, FrozenClock, ScriptedLLM]:
    """Build the runtime of the seed (all enabled modules, frozen clock, scripted model)."""
    modules = load_modules(settings.modules.enabled)
    import_adapter_modules(modules)
    clock = FrozenClock(now)
    llm = ScriptedLLM()
    runtime = build_runtime(settings, modules, clock=clock, services={LLM: lambda _scope: llm})
    return runtime, clock, llm


async def has_user_data(scope: Scope) -> bool:
    """Return whether the database holds data the seed must not mix with."""
    body = scope.service(BodyService)
    training = scope.service(TrainingService)
    nutrition = scope.service(NutritionService)
    today = scope.today()
    if await body.list_weights() or await body.list_photos():
        return True
    if await training.list_plans() or await training.list_workouts(limit=1):
        return True
    if await nutrition.list_meals():
        return True
    days = await nutrition.get_range(today - timedelta(days=730), today)
    return any(day.entry_count for day in days)


async def run_demo_seed(
    settings: Settings,
    *,
    days: int = DEFAULT_DAYS,
    seed: int = DEFAULT_SEED,
    now: datetime | None = None,
    if_empty: bool = False,
    language: Language = "en",
) -> DemoSummary | None:
    """Prepare the schema and fill an empty database with the demo.

    Args:
        settings: Settings of the target installation (database, data directory for the photos, time zone).
        days: Number of days up to today.
        seed: Random seed (same seed, days and day give the same data).
        now: Current time (default: the system time).
        if_empty: Return ``None`` instead of raising when the database already holds data.
        language: Language of the app and of every demo text (names, notes, assessments, reviews).

    Raises:
        DatabaseNotEmptyError: If the database already holds data (and ``if_empty`` is not set).
    """
    moment = now if now is not None else SystemClock().now()
    runtime, clock, llm = demo_runtime(settings, moment)
    try:
        await runtime.prepare_schema()
        async with runtime.lifespan("cli"), runtime.scope() as scope:
            occupied = await has_user_data(scope)
        if occupied:
            if if_empty:
                return None
            raise DatabaseNotEmptyError(
                "the database already holds data; the demo seed only fills an empty database"
            )
        return await DemoWriter(runtime, clock, llm, moment, seed=seed, language=language).write(days)
    finally:
        await runtime.aclose()


class DemoWriter:
    """Writes the plan day by day (one unit of work per day, the clock at each entry's time)."""

    def __init__(
        self,
        runtime: Runtime,
        clock: FrozenClock,
        llm: ScriptedLLM,
        now: datetime,
        *,
        seed: int,
        language: Language = "en",
    ) -> None:
        self._runtime = runtime
        self._clock = clock
        self._llm = llm
        self._now = now
        self._seed = seed
        self._language: Language = language
        self._foods: dict[str, str] = {}
        self._meals: dict[str, str] = {}
        self._routines: list[str] = []
        self._exercises: list[list[str]] = []

    async def write(self, days: int) -> DemoSummary:
        """Write the demo of the last ``days`` days and return what was written."""
        zone = self._runtime.settings.zone
        plan = plan_demo(local_date(self._now, zone), zone, days=days, seed=self._seed)
        summary = DemoSummary(first_day=plan[0].day, last_day=plan[-1].day)
        self._mark_last_photos(plan)
        self._clock.set(
            plan[0].weight.at - timedelta(minutes=5) if plan[0].weight else self._at_start(plan[0])
        )
        async with self._runtime.scope() as scope:
            await self._setup(scope, summary)
        for day in plan:
            async with self._runtime.scope() as scope:
                await self._write_day(scope, day, summary)
        self._clock.set(self._now)
        return summary

    def _at_start(self, day: DemoDay) -> datetime:
        return datetime.combine(day.day, datetime.min.time(), tzinfo=self._runtime.settings.zone) + timedelta(
            hours=6
        )

    def _mark_last_photos(self, plan: list[DemoDay]) -> None:
        """The newest photo round that already happened is always assessed."""
        done = [day for day in plan if day.photos is not None and day.photos.at <= self._now]
        if done and done[-1].photos is not None and done[-1].photos.round > 0:
            photos = done[-1].photos
            done[-1].photos = PlannedPhotos(
                at=photos.at,
                fat=photos.fat,
                round=photos.round,
                dx=photos.dx,
                scale=photos.scale,
                light=photos.light,
                assess=True,
            )

    # ----------------------------------------------------------------------------------------------
    async def _setup(self, scope: Scope, summary: DemoSummary) -> None:
        """Language, foods, saved meals, exercises and the training plan."""
        lang = self._language
        await scope.service(SettingsService).update(UserSettingsPatch(language=lang))
        foods = scope.service(FoodService)
        for key, food in FOODS.items():
            servings = (
                [Serving(label=serving_label(food.serving[0], lang), grams=food.serving[1])]
                if food.serving
                else []
            )
            created = await foods.create(
                FoodIn(name=food_name(key, lang), nutrients=food.nutrients(), servings=servings)
            )
            self._foods[key] = created.id
        summary.foods = len(self._foods)
        nutrition = scope.service(NutritionService)
        for template in SAVED_MEALS:
            assert template.saved is not None
            meal = await nutrition.create_meal(
                SavedMealIn(
                    name=template.saved.get(lang),
                    items=[
                        MealItemIn(food_id=self._foods[key], amount_g=grams) for key, grams in template.items
                    ],
                )
            )
            self._meals[template.saved.en] = meal.id
        summary.saved_meals = len(self._meals)
        training = scope.service(TrainingService)
        plan = await training.create_plan(
            PlanIn(name=PLAN_NAME.get(lang), note=PLAN_NOTE.get(lang), active=True)
        )
        await seed_exercises(scope.session)  # the built-in library, as at every app start (idempotent)
        library = {
            item.slug: item.id for item in await scope.service(ExerciseService).list_exercises() if item.slug
        }
        for routine in ROUTINES:
            ids = [library[exercise.slug] for exercise in routine.exercises]
            created = await training.create_routine(
                plan.id,
                RoutineIn(
                    name=routine.name.get(lang),
                    exercises=[
                        RoutineExerciseIn(
                            exercise_id=exercise_id,
                            target_sets=exercise.sets,
                            rep_min=exercise.rep_min,
                            rep_max=exercise.rep_max,
                            rest_s=exercise.rest_s,
                            weight_step_kg=exercise.step_kg,
                        )
                        for exercise_id, exercise in zip(ids, routine.exercises, strict=True)
                    ],
                ),
            )
            self._routines.append(created.id)
            self._exercises.append(ids)

    # ----------------------------------------------------------------------------------------------
    async def _write_day(self, scope: Scope, day: DemoDay, summary: DemoSummary) -> None:
        steps: list[tuple[datetime, Callable[[], Awaitable[None]]]] = []
        if day.budget is not None:
            budget = day.budget
            steps.append((self._at_start(day), lambda: self._budget(scope, budget)))
        if day.weight is not None:
            weight = day.weight
            steps.append(
                (weight.at, lambda: self._weight(scope, weight.at, weight.kg, weight.body_fat, summary))
            )
        if day.photos is not None:
            photos = day.photos
            steps.append((photos.at, lambda: self._photos(scope, day, photos, summary)))
        steps.extend(
            (meal.at, lambda meal=meal: self._meal(scope, day.day, meal, summary)) for meal in day.meals
        )
        if day.workout is not None:
            workout = day.workout
            steps.append((workout.start, lambda: self._workout(scope, workout, summary)))
        if day.review_at is not None:
            steps.append((day.review_at, lambda: self._review(scope, day.day, summary)))
        for at, step in sorted(steps, key=lambda item: item[0]):
            if at > self._now:
                continue
            self._clock.set(at)
            await step()
        summary.diary_days += int(any(meal.at <= self._now for meal in day.meals))

    async def _budget(self, scope: Scope, budget: Budget) -> None:
        await scope.service(NutritionService).set_budget(
            BudgetUpdate(kcal=budget.kcal, protein=budget.protein, fat=budget.fat, carbs=budget.carbs)
        )

    async def _weight(
        self, scope: Scope, at: datetime, kg: float, body_fat: float | None, summary: DemoSummary
    ) -> None:
        await scope.service(BodyService).add_weight(
            WeightIn(weight_kg=kg, measured_at=at, source="import", body_fat_pct=body_fat)
        )
        summary.weights += 1

    async def _meal(self, scope: Scope, day: date, meal: PlannedMeal, summary: DemoSummary) -> None:
        nutrition = scope.service(NutritionService)
        if meal.saved is not None and meal.portions is not None:
            await nutrition.log_meal(
                self._meals[meal.saved.en], LogMealIn(portions=meal.portions, day=day, meal=meal.meal)
            )
            summary.entries += 1
            return
        for key, grams in meal.items:
            food = FOODS[key]
            if food.count and food.serving is not None:
                entry = EntryIn(
                    food_id=self._foods[key],
                    day=day,
                    meal=meal.meal,
                    servings=round(grams / food.serving[1]),
                    serving_label=serving_label(food.serving[0], self._language),
                )
            else:
                entry = EntryIn(food_id=self._foods[key], day=day, meal=meal.meal, amount_g=grams)
            await nutrition.add_entry(entry)
            summary.entries += 1

    async def _workout(self, scope: Scope, planned: PlannedWorkout, summary: DemoSummary) -> None:
        training = scope.service(TrainingService)
        workout = await training.start_workout(WorkoutStart(routine_id=self._routines[planned.routine]))
        wanted = dict(zip(self._exercises[planned.routine], planned.sets, strict=True))
        for exercise in workout.exercises:
            sets = wanted.get(exercise.exercise_id, ())
            existing = sorted(exercise.sets, key=lambda item: item.set_index)
            for index in range(max(len(existing), len(sets))):
                if index < len(existing) and index < len(sets):
                    target = sets[index]
                    await training.update_set(
                        existing[index].id,
                        SetUpdate(weight_kg=target.weight_kg, reps=target.reps, warmup=target.warmup),
                    )
                elif index < len(sets):
                    target = sets[index]
                    await training.add_set(
                        workout.id,
                        SetIn(
                            exercise_id=exercise.exercise_id,
                            weight_kg=target.weight_kg,
                            reps=target.reps,
                            warmup=target.warmup,
                        ),
                    )
                else:
                    await training.delete_set(existing[index].id)
        if planned.note:
            await training.update_workout(workout.id, WorkoutUpdate(note=planned.note.get(self._language)))
        self._clock.set(min(planned.end, self._now))
        await training.finish_workout(workout.id)
        summary.workouts += 1

    async def _photos(self, scope: Scope, day: DemoDay, photos: PlannedPhotos, summary: DemoSummary) -> None:
        body = scope.service(BodyService)
        for pose in POSES:
            png = render_png(scene(pose, photos.fat, dx=photos.dx, scale=photos.scale, light=photos.light))
            image = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
            await body.add_photo(PhotoIn(pose=pose, image=image, day=day.day))
            summary.photos += 1
        if not photos.assess:
            return
        self._clock.set(photos.at + timedelta(minutes=5))
        earlier = await body.list_photos(end=day.day - timedelta(days=1))
        reference = min((photo.day for photo in earlier), default=None)
        if reference is not None:
            candidates = [photo.day for photo in earlier if photo.day <= day.day - timedelta(days=28)]
            reference = max(candidates) if candidates else reference
        trend = await body.trend(reference, day.day) if reference is not None else []
        change = trend[-1].trend_kg - trend[0].trend_kg if len(trend) >= 2 else 0.0
        rng = random.Random(f"{self._seed}:assessment:{photos.round}")
        self._llm.expect(
            texts.assessment(
                trend_body_fat(day.design_day), photos.fat, change, reference, self._language, rng
            )
        )
        await body.assess_photos(AssessmentIn(day=day.day))
        summary.assessments += 1

    async def _review(self, scope: Scope, sunday: date, summary: DemoSummary) -> None:
        monday = sunday - timedelta(days=6)
        numbers = await scope.service(InsightService).week_review(monday)
        rng = random.Random(f"{self._seed}:review:{monday.isoformat()}")
        self._llm.expect(texts.review(numbers, self._language, rng))
        coach = scope.service(CoachService)
        review = await coach.create_review(sunday)
        summary.reviews += 1
        if sunday + timedelta(days=7) <= local_date(self._now, self._runtime.settings.zone):
            self._clock.set(self._clock.now() + timedelta(days=1))  # opened the next morning
            await coach.mark_review_read(review.id)
