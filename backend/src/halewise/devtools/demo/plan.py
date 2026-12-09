# SPDX-License-Identifier: AGPL-3.0-only

"""The demo's timeline, planned without a database: every weigh-in, meal, workout and photo round.

Everything is derived from a fixed random seed and the day count, relative to "today": the same seed, ``days`` and
``now`` always give the same plan. The story behind the numbers is a six-month cut: the trend weight falls from
92 to 84 kg (fast at first, slower later), the scale's body fat from about 27 to 21 %, strength still goes up a bit
with double progression, the daily budget is lowered once half-way, and there is a week of holiday without
weigh-ins, logging or training.
"""

import random
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from halewise.core.i18n import Text
from halewise.devtools.demo.catalog import (
    BREAKFASTS,
    DINNERS,
    FOODS,
    LUNCHES,
    ROUTINES,
    SNACKS,
    WORKOUT_NOTES,
    DemoExercise,
    MealTemplate,
)
from halewise.modules.nutrition.ports import Budget, Meal

DEFAULT_SEED: Final = 141
DEFAULT_DAYS: Final = 182
DESIGN_DAYS: Final = 182
"""Length of the cut the story is written for; with more ``days`` the time before it is flat maintenance."""

START_KG: Final = 92.0
END_KG: Final = 84.0
START_BODY_FAT: Final = 27.5
END_BODY_FAT: Final = 21.0
HOLIDAY: Final = range(112, 119)
"""Design days of the holiday week (no weigh-ins, no diary, no training)."""
BUDGET_CHANGE_DAY: Final = 91
"""Design day on which the budget is lowered."""
BUDGETS: Final = (
    Budget(kcal=2250, protein=150, fat=70, carbs=245),
    Budget(kcal=2100, protein=150, fat=65, carbs=215),
)
TRAINING_WEEKDAYS: Final = (0, 1, 3, 5)
"""Monday, Tuesday, Thursday, Saturday (upper/lower split, four times a week)."""
PHOTO_INTERVALS: Final = (7, 10, 14, 14)
"""Days between two photo rounds (picked at random)."""
REVIEW_WEEKS: Final = 6
"""Weekly reviews for the newest complete weeks."""
PROTEIN_FOODS: Final = frozenset(
    {"chicken", "beef", "tuna", "salmon", "whey", "skyr", "greek_yogurt", "cottage_cheese"}
)
"""Lean protein sources whose portions are sized to the day's protein target."""
PROTEIN_TARGET: Final = (1.05, 0.06)
"""Mean and spread of the day's protein relative to the budget: the goal is reached on about three of four days."""


@dataclass(frozen=True, slots=True)
class PlannedWeight:
    """A morning weigh-in."""

    at: datetime
    kg: float
    body_fat: float | None


@dataclass(frozen=True, slots=True)
class PlannedMeal:
    """One meal: single foods with grams (or servings), or a saved meal in ``portions``."""

    meal: Meal
    at: datetime
    items: tuple[tuple[str, float], ...]
    """``(food key, grams)``; for foods logged in servings the grams are whole servings."""
    saved: Text | None = None
    portions: float | None = None
    """Set when the meal is logged as the saved meal ``saved``."""


@dataclass(frozen=True, slots=True)
class PlannedSet:
    """A set as it was performed."""

    weight_kg: float
    reps: int
    warmup: bool = False


@dataclass(frozen=True, slots=True)
class PlannedWorkout:
    """A workout of a routine of the plan."""

    routine: int
    """Index into :data:`~halewise.devtools.demo.catalog.ROUTINES`."""
    start: datetime
    end: datetime
    sets: tuple[tuple[PlannedSet, ...], ...]
    """Per routine exercise (same order), warm-ups first."""
    note: Text | None = None


@dataclass(frozen=True, slots=True)
class PlannedPhotos:
    """A round of progress photos (front and side)."""

    at: datetime
    fat: float
    """Body look in ``[0, 1]`` for the silhouette (1 = start of the cut)."""
    round: int
    """Number of the round in the whole cut (0 = first)."""
    dx: float
    scale: float
    light: float
    assess: bool = False
    """Whether the coach assesses this round."""


@dataclass(slots=True)
class DemoDay:
    """Everything that happens on one day."""

    day: date
    design_day: int
    weight: PlannedWeight | None = None
    budget: Budget | None = None
    """Set on the days the budget changes (from this day on)."""
    meals: list[PlannedMeal] = field(default_factory=list)
    workout: PlannedWorkout | None = None
    photos: PlannedPhotos | None = None
    review_at: datetime | None = None
    """Sunday evening on which the coach writes the weekly review."""


def progress(design_day: int) -> float:
    """Position in the cut, ``0`` (start, also before it) to ``1`` (today)."""
    return min(max(design_day / (DESIGN_DAYS - 1), 0.0), 1.0)


def trend_kg(design_day: int) -> float:
    """The underlying trend weight: fast loss at first, slower later."""
    return END_KG + (START_KG - END_KG) * (1 - progress(design_day)) ** 1.25


def trend_body_fat(design_day: int) -> float:
    """The underlying body fat of the scale."""
    return END_BODY_FAT + (START_BODY_FAT - END_BODY_FAT) * (1 - progress(design_day)) ** 1.15


def budget_on(design_day: int) -> Budget:
    """Daily budget valid on a design day."""
    return BUDGETS[0] if design_day < BUDGET_CHANGE_DAY else BUDGETS[1]


def kcal_of(items: tuple[tuple[str, float], ...]) -> float:
    """Energy of food items."""
    return sum(FOODS[key].kcal * grams / 100 for key, grams in items)


def nutrient_of(meals: list[PlannedMeal], nutrient: str) -> float:
    """Total of a nutrient (``kcal``, ``protein``, ...) over planned meals, saved meals in their portions."""
    return sum(
        FOODS[key].nutrients()[nutrient] * grams / 100 * (meal.portions or 1.0)
        for meal in meals
        for key, grams in meal.items
    )


def _round_to(value: float, step: float) -> float:
    return round(round(value / step) * step, 2)


class _Clock:
    """Local times of one day as aware datetimes."""

    def __init__(self, zone: ZoneInfo) -> None:
        self._zone = zone

    def at(self, day: date, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(day, time(hour, minute), tzinfo=self._zone)


def plan_demo(
    today: date, zone: ZoneInfo, *, days: int = DEFAULT_DAYS, seed: int = DEFAULT_SEED
) -> list[DemoDay]:
    """Return the plan of every day from ``today - days + 1`` to ``today`` (oldest first).

    Times may lie later on ``today`` than "now"; the caller skips those.

    Raises:
        ValueError: If ``days`` is smaller than 7.
    """
    if days < 7:
        raise ValueError("the demo needs at least 7 days")
    clock = _Clock(zone)
    first = today - timedelta(days=days - 1)
    offset = DESIGN_DAYS - days
    plan = [DemoDay(day=first + timedelta(days=i), design_day=i + offset) for i in range(days)]
    _plan_weights(plan, clock, random.Random(f"{seed}:weight"))
    _plan_meals(plan, clock, random.Random(f"{seed}:nutrition"))
    _plan_training(plan, clock, random.Random(f"{seed}:training"))
    _plan_photos(plan, clock, random.Random(f"{seed}:photos"))
    _plan_reviews(plan, clock)
    return plan


# --------------------------------------------------------------------------------------------------
# Weight and body fat
# --------------------------------------------------------------------------------------------------
def _plan_weights(plan: list[DemoDay], clock: _Clock, rng: random.Random) -> None:
    outliers = set(rng.sample(range(len(plan)), k=min(3, len(plan) // 30)))
    water = 0.0
    after_holiday = 0.0
    for index, day in enumerate(plan):
        water = 0.6 * water + rng.gauss(0, 0.3)  # day-to-day water swings, correlated
        if day.design_day in HOLIDAY:
            after_holiday = 1.1  # salty food and less training: water on the scale after the holiday
            rng.random()
            continue
        if rng.random() < 0.1:  # forgot to weigh in
            continue
        weekend = 0.35 if day.day.weekday() == 0 else 0.0  # Monday after the weekend
        spike = rng.uniform(1.5, 2.1) if index in outliers else 0.0
        kg = trend_kg(day.design_day) + water + weekend + after_holiday + spike
        after_holiday *= 0.6
        body_fat: float | None = round(trend_body_fat(day.design_day) + rng.gauss(0, 1.1), 1)
        if rng.random() < 0.05:  # bare feet missed the electrodes
            body_fat = None
        day.weight = PlannedWeight(
            at=clock.at(day.day, 6, rng.randint(40, 59)) + timedelta(minutes=rng.randint(0, 35)),
            kg=round(kg, 1),
            body_fat=body_fat,
        )


# --------------------------------------------------------------------------------------------------
# Nutrition
# --------------------------------------------------------------------------------------------------
def _scaled(template: MealTemplate, factor: float, rng: random.Random) -> tuple[tuple[str, float], ...]:
    items = []
    for key, grams in template.items:
        food = FOODS[key]
        amount = grams * factor * rng.uniform(0.9, 1.1)
        if food.count and food.serving is not None:
            amount = max(1, round(amount / food.serving[1])) * food.serving[1]
        else:
            amount = max(5.0, _round_to(amount, 5))
        items.append((key, amount))
    return tuple(items)


def _plan_meals(plan: list[DemoDay], clock: _Clock, rng: random.Random) -> None:
    budget: Budget | None = None
    for day in plan:
        current = budget_on(day.design_day)
        if current != budget:
            day.budget = budget = current
        today = day is plan[-1]  # always a normal day: what is already eaten shows up, the rest comes later
        skip = rng.random() < 0.1 and not today
        partial = rng.random() < 0.05 and not today
        if day.design_day in HOLIDAY or skip:
            continue
        weekend = day.day.weekday() >= 5
        target = current.kcal * rng.gauss(0.97, 0.06) * (1.1 if weekend else 1.0)
        dinners = [d for d in DINNERS if weekend or not d.weekend_only]
        if day.day.weekday() == 5 and rng.random() < 0.5:
            dinners = [d for d in DINNERS if d.weekend_only]
        chosen: list[tuple[Meal, MealTemplate, datetime]] = [
            (
                "breakfast",
                rng.choice(BREAKFASTS),
                clock.at(day.day, 7 + int(weekend) * 2, rng.randint(15, 55)),
            ),
            ("lunch", rng.choice(LUNCHES), clock.at(day.day, 12, rng.randint(10, 59))),
        ]
        roll = rng.random()
        snack_count = 0 if roll < 0.15 else 1 if roll < 0.75 else 2
        chosen.extend(
            ("snack", rng.choice(SNACKS), clock.at(day.day, 15 + 6 * number, rng.randint(0, 45)))
            for number in range(snack_count)
        )
        chosen.append(("dinner", rng.choice(dinners), clock.at(day.day, 19, rng.randint(0, 50))))
        if partial:  # logged only the first two meals
            chosen = chosen[:2]
        base = sum(kcal_of(template.items) for _, template, _ in chosen)
        factor = min(max(target / base, 0.75), 1.35)
        meals: list[PlannedMeal] = []
        for meal, template, at in chosen:
            if template.saved and rng.random() < 0.6:
                portions = max(0.5, round(factor * 4) / 4)
                meals.append(PlannedMeal(meal, at, template.items, template.saved, portions))
            else:
                meals.append(PlannedMeal(meal, at, _scaled(template, factor, rng)))
        protein = current.protein * rng.gauss(*PROTEIN_TARGET)
        day.meals = sorted(_balance_protein(meals, protein), key=lambda meal: meal.at)


def _balance_protein(meals: list[PlannedMeal], target: float) -> list[PlannedMeal]:
    """Size the lean protein portions of single-food meals so the day lands near ``target`` grams of protein.

    The other gram-weighed foods of those meals shrink or grow in turn so the energy stays about the same. Saved
    meals and foods counted in servings stay as they are, so a day without much room keeps missing its target.
    """
    adjustable = [meal for meal in meals if meal.saved is None]
    lean = [(key, grams) for meal in adjustable for key, grams in meal.items if key in PROTEIN_FOODS]
    rest = [
        (key, grams)
        for meal in adjustable
        for key, grams in meal.items
        if key not in PROTEIN_FOODS and not FOODS[key].count
    ]
    lean_protein = sum(FOODS[key].protein * grams / 100 for key, grams in lean)
    if lean_protein <= 0:
        return meals
    other_protein = nutrient_of(meals, "protein") - lean_protein
    lean_scale = min(max((target - other_protein) / lean_protein, 0.7), 1.6)
    lean_kcal, rest_kcal = kcal_of(tuple(lean)), kcal_of(tuple(rest))
    rest_scale = min(max(1 - lean_kcal * (lean_scale - 1) / rest_kcal, 0.8), 1.2) if rest_kcal > 0 else 1.0

    def resize(key: str, grams: float) -> tuple[str, float]:
        if FOODS[key].count:
            return key, grams
        scale = lean_scale if key in PROTEIN_FOODS else rest_scale
        return key, max(5.0, _round_to(grams * scale, 5))

    return [
        meal if meal.saved is not None else replace(meal, items=tuple(resize(*item) for item in meal.items))
        for meal in meals
    ]


# --------------------------------------------------------------------------------------------------
# Training (double progression)
# --------------------------------------------------------------------------------------------------
@dataclass(slots=True)
class _Lift:
    weight: float
    reps: list[int]


def _start(exercise: DemoExercise) -> _Lift:
    reps = [exercise.rep_min + 1] + [exercise.rep_min] * (exercise.sets - 1)
    return _Lift(exercise.start_kg, reps)


def _next_session(lift: _Lift, exercise: DemoExercise, rng: random.Random, gain: float) -> list[int]:
    """Advance a lift by one session and return the repetitions performed."""
    if all(reps >= exercise.rep_max for reps in lift.reps):
        lift.weight = round(lift.weight + exercise.step_kg, 2)
        lift.reps = [exercise.rep_min + 1] + [exercise.rep_min] * (exercise.sets - 1)
        return list(lift.reps)
    reps: list[int] = []
    for index, before in enumerate(lift.reps):
        value = min(exercise.rep_max, before + (1 if rng.random() < gain - 0.1 * index else 0))
        if reps:
            value = min(value, reps[-1])
        reps.append(value)
    lift.reps = reps
    if rng.random() < 0.07:  # a bad day: one rep less on every set, the next session starts from there again
        return [max(1, value - 1) for value in reps]
    return reps


def _sets(lift: _Lift, exercise: DemoExercise, reps: list[int]) -> tuple[PlannedSet, ...]:
    warmups: list[PlannedSet] = []
    if exercise.warmups:
        warmups = [
            PlannedSet(_round_to(lift.weight * 0.45, 2.5), 8, warmup=True),
            PlannedSet(_round_to(lift.weight * 0.7, 2.5), 4, warmup=True),
        ]
    return (*warmups, *(PlannedSet(lift.weight, value) for value in reps))


def _plan_training(plan: list[DemoDay], clock: _Clock, rng: random.Random) -> None:
    lifts = {
        (r, e): _start(exercise)
        for r, routine in enumerate(ROUTINES)
        for e, exercise in enumerate(routine.exercises)
    }
    routine = 0
    for day in plan:
        skip = rng.random() < 0.12
        if day.day.weekday() not in TRAINING_WEEKDAYS or day.design_day in HOLIDAY or skip:
            continue
        gain = 0.6 - 0.15 * progress(day.design_day)  # progress slows down the longer the cut runs
        sets = []
        for e, exercise in enumerate(ROUTINES[routine].exercises):
            lift = lifts[(routine, e)]
            sets.append(_sets(lift, exercise, _next_session(lift, exercise, rng, gain)))
        start = (
            clock.at(day.day, 10, rng.randint(0, 30))
            if day.day.weekday() == 5
            else clock.at(day.day, 17, rng.randint(20, 59))
        )
        note = rng.choice(WORKOUT_NOTES) if rng.random() < 0.08 else None
        day.workout = PlannedWorkout(
            routine=routine,
            start=start,
            end=start + timedelta(minutes=rng.randint(55, 80)),
            sets=tuple(sets),
            note=note,
        )
        routine = (routine + 1) % len(ROUTINES)


# --------------------------------------------------------------------------------------------------
# Progress photos and weekly reviews
# --------------------------------------------------------------------------------------------------
def _plan_photos(plan: list[DemoDay], clock: _Clock, rng: random.Random) -> None:
    by_design_day = {day.design_day: day for day in plan}
    design_day, number = 0, 0
    while design_day < DESIGN_DAYS:
        jitter = (rng.uniform(-8, 8), rng.uniform(0.97, 1.02), rng.uniform(-0.6, 0.6))
        day = by_design_day.get(design_day)
        if day is not None:
            fat = (trend_kg(design_day) - END_KG) / (START_KG - END_KG)
            day.photos = PlannedPhotos(
                at=clock.at(day.day, 7, 50),
                fat=round(fat, 3),
                round=number,
                dx=jitter[0],
                scale=jitter[1],
                light=jitter[2],
                assess=number >= 2 and number % 2 == 0,
            )
        design_day += rng.choice(PHOTO_INTERVALS)
        number += 1


def _plan_reviews(plan: list[DemoDay], clock: _Clock) -> None:
    first = plan[0].day
    sundays = [day for day in plan if day.day.weekday() == 6 and day.day - timedelta(days=6) >= first]
    for day in sundays[-REVIEW_WEEKS:]:
        day.review_at = clock.at(day.day, 20, 30)
