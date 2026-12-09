# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``insights`` module: the only file other modules may import.

Insights only *reads* (through the ports of lower modules) and aggregates for the start page, the dashboard and the
coach's context. Ports change additively only.
"""

from datetime import date
from typing import Final, Literal, Protocol

from halewise.contracts.base import ContractModel

VOLUME_LOW_SETS = 10
"""Fewer working sets per muscle group and week count as too little (yellow)."""
VOLUME_HIGH_SETS = 20
"""More working sets per muscle group and week count as too much (red)."""


class RoutineRef(ContractModel):
    """A routine to start."""

    id: str
    name: str
    plan_name: str | None = None


class WorkoutRef(ContractModel):
    """A workout (open or the last finished one)."""

    id: str
    name: str
    day: date


class MacroBalance(ContractModel):
    """Eaten amount against the budget for one value (kcal or grams)."""

    eaten: float
    budget: float


class Today(ContractModel):
    """Everything the start page shows."""

    day: date
    kcal: MacroBalance
    protein: MacroBalance
    carbs: MacroBalance
    fat: MacroBalance
    next_routine: RoutineRef | None = None
    """What "Training starten" starts (the next routine of the active plan)."""
    open_workout: WorkoutRef | None = None
    """A workout that was started and not finished (continue it instead)."""
    last_workout: WorkoutRef | None = None
    trend_kg: float | None = None
    """Latest trend weight."""
    trend_change_week_kg: float | None = None
    """Change of the trend weight over the last 7 days (negative = down; a rolling value, not the calendar week)."""


class MuscleVolume(ContractModel):
    """Working sets of one muscle group in one week, Monday to Sunday (secondary groups count half)."""

    group: str
    label: str
    sets: float
    status: str
    """``low``, ``ok`` or ``high`` against the group's limits (mostly 10–20) – the traffic light."""
    region: str | None = None
    """Body region (``legs``, ...) for grouped displays."""
    region_label: str | None = None
    min_sets: int | None = None
    max_sets: int | None = None


class NutritionDay(ContractModel):
    """kcal and macros of one diary day."""

    day: date
    kcal: float
    protein: float
    carbs: float
    fat: float


class WeightPoint(ContractModel):
    """Scale and trend weight of one day."""

    day: date
    scale_kg: float
    trend_kg: float


class Dashboard(ContractModel):
    """Everything the dashboard shows."""

    today: Today
    volume: list[MuscleVolume]
    """All muscle groups in display order (also those with 0 sets)."""
    workouts_week: int
    """Finished workouts in the current week (Monday to today)."""
    nutrition: list[NutritionDay]
    """The current week, Monday to today, oldest first."""
    kcal_budget: float
    weight: list[WeightPoint]
    """The last 30 days with measurements."""


type ExerciseTrend = Literal["up", "flat", "down"]
"""Best performance of the week against the last one before: better, about the same (±1 %), worse."""

type RecordKind = Literal["estimated_1rm", "volume", "heaviest"]
"""Kind of a personal record: estimated 1RM (Epley), weight × reps of one session, heaviest working weight."""


class ExerciseRecord(ContractModel):
    """A personal record set in the week (beats every earlier session of the exercise)."""

    exercise_id: str
    exercise_name: str
    kind: RecordKind
    value: float
    previous: float
    """Best value before the week."""
    day: date


class ExerciseProgress(ContractModel):
    """How an exercise trained in the week developed."""

    exercise_id: str
    exercise_name: str
    sessions: int
    """Sessions with counted sets in the week."""
    trend: ExerciseTrend | None = None
    """Best session of the week against the last session before it (estimated 1RM, then volume); ``None`` when
    there is no earlier session."""
    estimated_1rm_kg: float
    """Best Epley estimate of the week."""
    previous_1rm_kg: float | None = None
    """Epley estimate of the last session before the week."""


class WeekTraining(ContractModel):
    """Training of one week."""

    workouts: int
    """Finished workouts."""
    planned: int | None = None
    """Routines of the active plan (each once a week); ``None`` without an active plan."""
    volume: list[MuscleVolume]
    """Working sets per muscle group against its limits, all groups in display order (also those with 0 sets)."""
    records: list[ExerciseRecord]
    exercises: list[ExerciseProgress]
    """Exercises trained in the week, by name."""


class MacroTargets(ContractModel):
    """Daily budget: kcal and macros in grams."""

    kcal: float
    protein: float
    carbs: float
    fat: float


class WeekNutrition(ContractModel):
    """Food diary of one week (only days up to today count)."""

    days_logged: int
    """Days with at least one entry."""
    protein_goal_days: int
    """Days on which the eaten protein reached the budget."""
    avg_kcal: float | None = None
    """Average of the logged days (``None`` without any)."""
    avg_protein: float | None = None
    avg_carbs: float | None = None
    avg_fat: float | None = None
    budget: MacroTargets
    """Daily budget (the current one)."""
    days: list[NutritionDay]
    """Every day of the week up to today, oldest first."""


class WeekWeight(ContractModel):
    """Trend weight of one week: from the end of the previous week to the last measured day of this week."""

    measurements: int
    """Measured days in the week."""
    start_kg: float | None = None
    """Trend at the start: last measured day before Monday (else the first day of the week)."""
    start_day: date | None = None
    end_kg: float | None = None
    """Trend at the last measured day of the week."""
    end_day: date | None = None
    change_kg: float | None = None
    """``end_kg - start_kg`` (negative = down); ``None`` with fewer than two points."""
    rate_kg_week: float | None = None
    """Change scaled to 7 days (the two points can be further apart than a week)."""
    previous_change_kg: float | None = None
    """Change of the previous week, computed the same way."""
    previous_rate_kg_week: float | None = None


class BodyFatTrend(ContractModel):
    """Body fat from the scale in the week (unreliable, only the direction counts)."""

    start_pct: float | None = None
    """Body fat trend at the last day with a value before the week (else the first one in the week)."""
    end_pct: float | None = None
    """Body fat trend at the last day of the week with a value."""
    change_pct: float | None = None
    """``end_pct - start_pct``; ``None`` if both are the same day."""


type AssessmentDirection = Literal["better", "same", "worse"]
"""How the body looks compared with the reference photos (``body``: besser, gleich, schlechter)."""

type AssessmentRecommendation = Literal["continue_cut", "maintain", "bulk", "recomp"]
"""What to do next (``body``: diaet_weiter, halten, aufbau, recomp)."""


class PhotoAssessment(ContractModel):
    """A rough AI assessment of the progress photos of one day (from ``body``)."""

    day: date
    """Day of the assessed photos."""
    reference_day: date | None = None
    """Day of the comparison photos; ``None`` without earlier photos."""
    body_fat_from_pct: float | None = None
    """Lower end of the rough body fat range in percent."""
    body_fat_to_pct: float | None = None
    """Upper end of the rough body fat range in percent."""
    direction: AssessmentDirection | None = None
    recommendation: AssessmentRecommendation | None = None
    reason: str | None = None
    """Short reason, in the language the user had chosen when the photos were assessed."""


class WeekReview(ContractModel):
    """All important numbers of one week, Monday to Sunday (for the weekly review and the start page).

    A part is ``None`` when its module is switched off. In the current week only the days up to today count.
    """

    week_start: date
    """Monday."""
    week_end: date
    """Sunday."""
    iso_week: int
    """Calendar week (ISO 8601)."""
    days_elapsed: int
    """Days of the week up to today (7 for a past week, 0 for a future one)."""
    training: WeekTraining | None = None
    nutrition: WeekNutrition | None = None
    weight: WeekWeight | None = None
    body_fat: BodyFatTrend | None = None
    """Body fat trend of the scale in the week; ``None`` without body fat values in the week or without ``body``."""
    photo_assessment: PhotoAssessment | None = None
    """The newest photo assessment up to the end of the week; ``None`` without one or without ``body``."""


KCAL_PER_KG: Final = 7700
"""Energy of one kilogram of body weight change (fat tissue, rule of thumb) for the maintenance estimate."""

MAX_STATS_DAYS: Final = 731
"""Longest range of the statistics endpoints (two years, as ``nutrition.ports.MAX_RANGE_DAYS``)."""

MIN_LOGGED_DAYS_FOR_ESTIMATE: Final = 4
"""Logged diary days a week needs for a maintenance estimate (fewer days make the average intake unreliable)."""

MIN_TREND_SPAN_DAYS: Final = 5
"""Days the two trend points of a maintenance estimate must lie apart (a shorter span gives wild values)."""


class StatsNutritionDay(ContractModel):
    """kcal and macros of one day against the budget valid that day (one point of the daily series)."""

    day: date
    logged: bool
    """Whether anything was logged (on other days all values are 0)."""
    kcal: float
    protein: float
    carbs: float
    fat: float
    kcal_budget: float
    protein_budget: float


class StatsNutritionWeek(ContractModel):
    """Averages of one week, Monday to Sunday, over its logged days inside the range."""

    week_start: date
    """Monday (may lie before the range: only days inside the range count)."""
    days: int
    """Days of the week inside the range (and up to today)."""
    days_logged: int
    protein_goal_days: int
    """Logged days on which the protein budget was reached."""
    avg_kcal: float | None = None
    """``None`` without a logged day (also the other averages)."""
    avg_kcal_budget: float | None = None
    """Average budget of the week's days inside the range (the budget can change within a week)."""
    avg_protein: float | None = None
    avg_carbs: float | None = None
    avg_fat: float | None = None


class MacroSplit(ContractModel):
    """Share of the kcal from protein, carbs and fat in percent (4/4/9 kcal per gram; sums to about 100)."""

    protein_pct: float
    carbs_pct: float
    fat_pct: float


class MicroAverage(ContractModel):
    """Average daily amount of a micronutrient against its DGE reference value."""

    code: str
    label: str
    unit: str
    group: str
    """``macro`` (fiber, sugar, salt), ``vitamin`` or ``mineral``."""
    reference: float
    """DGE reference value per day."""
    upper_limit: bool
    """Whether the reference is a maximum (salt, sugar) – then less is better."""
    avg: float
    """Average per logged day (days on which no food knew the nutrient count as 0)."""
    pct: float
    """``avg`` in percent of the reference."""
    days_known: int
    """Logged days on which at least one food knew the nutrient (low = the average is uncertain)."""


class TopFood(ContractModel):
    """A food logged often."""

    food_id: str
    name: str
    brand: str | None = None
    count: int
    """How often it was logged (from the start of the range to today)."""


class NutritionStats(ContractModel):
    """Food diary statistics of a range (for the "Nutrition" tab of the statistics page)."""

    start: date
    """First day of the range (without ``from``: the first logged day of the last two years)."""
    end: date
    """Last day of the range (at most today)."""
    days_total: int
    days_logged: int
    protein_goal_days: int
    protein_goal_rate: float | None = None
    """Share of the logged days on which the protein budget was reached (0–1); ``None`` without logged days."""
    avg_kcal: float | None = None
    """Average of the logged days (also protein, carbs and fat)."""
    avg_kcal_budget: float | None = None
    """Average budget of all days of the range."""
    avg_protein: float | None = None
    avg_carbs: float | None = None
    avg_fat: float | None = None
    macro_split: MacroSplit | None = None
    """Eaten macro shares over all logged days; ``None`` without kcal from macros."""
    budget_split: MacroSplit | None = None
    """Macro shares of the current budget (for comparison)."""
    days: list[StatsNutritionDay]
    """Every day of the range, oldest first."""
    weeks: list[StatsNutritionWeek]
    """Every week touching the range, oldest first."""
    micros: list[MicroAverage]
    """Every nutrient with a DGE reference, in the display order of ``foods``."""
    top_foods: list[TopFood]
    """The most often logged foods (at most 10)."""


class StatsBodyDay(ContractModel):
    """Scale and trend of one measured day (one point of the daily series)."""

    day: date
    scale_kg: float
    trend_kg: float
    outlier: bool = False
    body_fat_pct: float | None = None
    """Scale's body fat estimate (jumps a lot, only the trend is meaningful)."""
    body_fat_trend_pct: float | None = None


class StatsBodyWeek(ContractModel):
    """Trend weight of one week, Monday to Sunday (same rules as ``WeekWeight``)."""

    week_start: date
    measurements: int
    """Measured days in the week."""
    end_kg: float | None = None
    """Trend at the last measured day of the week."""
    change_kg: float | None = None
    """From the last measured day before Monday to the last one of the week; ``None`` with fewer than two points."""
    rate_kg_week: float | None = None
    """``change_kg`` scaled to 7 days."""
    body_fat_trend_pct: float | None = None
    """Body fat trend at the last day of the week with a body fat value."""


class BodyStats(ContractModel):
    """Weight statistics of a range (for the "Body" tab of the statistics page)."""

    start: date
    """First day of the range (without ``from``: the first measured day)."""
    end: date
    measurements: int
    """Measured days in the range."""
    start_kg: float | None = None
    """Trend at the first measured day of the range."""
    end_kg: float | None = None
    """Trend at the last measured day of the range."""
    change_kg: float | None = None
    rate_kg_week: float | None = None
    """Average change per week over the range."""
    body_fat_start_pct: float | None = None
    """Body fat trend at the first day of the range with a value (also ``end`` and ``change``)."""
    body_fat_end_pct: float | None = None
    body_fat_change_pct: float | None = None
    days: list[StatsBodyDay]
    """Measured days of the range, oldest first."""
    weeks: list[StatsBodyWeek]
    """Every week touching the range, oldest first."""
    photo_days: list[date]
    """Days with progress photos in the range, oldest first (e.g. markers on the chart)."""
    photo_assessments: list[PhotoAssessment] | None = None
    """Photo assessments in the range (by photo day), oldest first; ``None`` when ``body`` is switched off."""


class StatsRelationDay(ContractModel):
    """Intake and trend weight of one day (for an overlay chart)."""

    day: date
    kcal: float | None = None
    """``None`` when nothing was logged."""
    kcal_budget: float | None = None
    trend_kg: float | None = None
    """``None`` on days without a measurement."""


class StatsRelationWeek(ContractModel):
    """Actual maintenance of one week from intake and trend change."""

    week_start: date
    days_logged: int
    avg_kcal: float | None = None
    """Average intake of the logged days."""
    avg_kcal_budget: float | None = None
    """Average budget of the week's days inside the range."""
    change_kg: float | None = None
    """Trend change from the last measured day before the week's first day in the range to its last measured day."""
    trend_days: int | None = None
    """Days between these two trend points."""
    maintenance_kcal: float | None = None
    """``avg_kcal - change_kg × 7700 / trend_days``; ``None`` with fewer than 4 logged days or trend points
    less than 5 days apart."""


class RelationStats(ContractModel):
    """Intake against weight change in a range (for the "Relations" tab of the statistics page)."""

    start: date
    end: date
    days_logged: int
    maintenance_kcal: float | None = None
    """Actual maintenance over the whole range (steadier than single weeks; same formula and limits)."""
    avg_kcal: float | None = None
    """Average intake of the logged days of the range."""
    change_kg: float | None = None
    """Trend change from the last measured day before the range (else its first) to its last measured day."""
    trend_days: int | None = None
    days: list[StatsRelationDay]
    """Every day of the range, oldest first."""
    weeks: list[StatsRelationWeek]
    """Every week touching the range, oldest first."""


class InsightService(Protocol):
    """Read-only aggregation across modules."""

    async def today(self) -> Today:
        """Return the start page data for today."""
        ...

    async def dashboard(self) -> Dashboard:
        """Return the dashboard data."""
        ...

    async def week_review(self, week_start: date | None = None) -> WeekReview:
        """Return the numbers of one week, Monday to Sunday.

        Args:
            week_start: Any day of the wanted week (default: the current week); it is moved to its Monday.
        """
        ...

    async def nutrition_stats(self, start: date | None = None, end: date | None = None) -> NutritionStats:
        """Return the food diary statistics of a range.

        Args:
            start: First day; ``None`` = everything (from the first logged day of the last two years).
            end: Last day (default and at most: today).

        Raises:
            ValidationFailedError: If ``start`` is after ``end`` or the range has more than
                :data:`MAX_STATS_DAYS` days.
        """
        ...

    async def body_stats(self, start: date | None = None, end: date | None = None) -> BodyStats:
        """Return the weight statistics of a range (``start`` ``None`` = from the first measurement).

        Raises:
            ValidationFailedError: As :meth:`nutrition_stats`.
        """
        ...

    async def relation_stats(self, start: date | None = None, end: date | None = None) -> RelationStats:
        """Return intake against weight change and the actual maintenance per week of a range.

        ``start`` ``None`` = from the first logged day of the last two years.

        Raises:
            ValidationFailedError: As :meth:`nutrition_stats`.
        """
        ...

    async def context_summary(self) -> str:
        """Return a short summary for the coach's system prompt (a few lines, in the user's language)."""
        ...
