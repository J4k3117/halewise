# SPDX-License-Identifier: AGPL-3.0-only

"""Pure calculations of the statistics endpoints (no I/O, easy to test).

Weeks run Monday to Sunday; a week at the edge of a range only counts its days inside the range.
"""

from collections.abc import Iterator, Sequence
from datetime import date, timedelta

from halewise.core.errors import ValidationFailedError
from halewise.core.i18n import Language, Text
from halewise.modules.body.ports import PhotoAssessment as BodyPhotoAssessment
from halewise.modules.body.ports import TrendPoint
from halewise.modules.foods.ports import NUTRIENTS, nutrient_label
from halewise.modules.insights.ports import (
    KCAL_PER_KG,
    MAX_STATS_DAYS,
    MIN_LOGGED_DAYS_FOR_ESTIMATE,
    MIN_TREND_SPAN_DAYS,
    AssessmentDirection,
    AssessmentRecommendation,
    BodyFatTrend,
    MacroSplit,
    MicroAverage,
    PhotoAssessment,
    StatsBodyDay,
    StatsBodyWeek,
    StatsNutritionDay,
    StatsNutritionWeek,
    StatsRelationDay,
    StatsRelationWeek,
    WeekWeight,
)
from halewise.modules.nutrition.ports import DayTotals

KCAL_PER_GRAM = {"protein": 4.0, "carbs": 4.0, "fat": 9.0}
"""Energy per gram of the macros for the kcal shares."""

DIRECTIONS: dict[str, AssessmentDirection] = {"besser": "better", "gleich": "same", "schlechter": "worse"}
"""The direction of a ``body`` photo assessment in the English codes of the insights DTO."""

RECOMMENDATIONS: dict[str, AssessmentRecommendation] = {
    "diaet_weiter": "continue_cut",
    "halten": "maintain",
    "aufbau": "bulk",
    "recomp": "recomp",
}
"""The recommendation of a ``body`` photo assessment in the English codes of the insights DTO."""


def monday_of(day: date) -> date:
    """Return the Monday of the week of ``day``."""
    return day - timedelta(days=day.weekday())


def weight_change(points: Sequence[TrendPoint], start: date, end: date) -> WeekWeight:
    """Trend weight from the last measured day before ``start`` (else the first in the week) to the last one."""
    inside = [point for point in points if start <= point.day <= end]
    before = [point for point in points if point.day < start]
    first = before[-1] if before else (inside[0] if inside else None)
    last = inside[-1] if inside else None
    result = WeekWeight(
        measurements=len(inside),
        start_kg=first.trend_kg if first is not None else None,
        start_day=first.day if first is not None else None,
        end_kg=last.trend_kg if last is not None else None,
        end_day=last.day if last is not None else None,
    )
    if first is not None and last is not None and first.day < last.day:
        change = last.trend_kg - first.trend_kg
        result.change_kg = round(change, 2)
        result.rate_kg_week = round(change / (last.day - first.day).days * 7, 2)
    return result


def body_fat_change(points: Sequence[TrendPoint], start: date, end: date) -> BodyFatTrend | None:
    """Body fat trend like :func:`weight_change`; ``None`` without a body fat value between ``start`` and ``end``."""
    values = [
        (point.day, point.body_fat_trend_pct) for point in points if point.body_fat_trend_pct is not None
    ]
    inside = [item for item in values if start <= item[0] <= end]
    if not inside:
        return None
    before = [item for item in values if item[0] < start]
    first = before[-1] if before else inside[0]
    last = inside[-1]
    return BodyFatTrend(
        start_pct=first[1],
        end_pct=last[1],
        change_pct=round(last[1] - first[1], 1) if first[0] < last[0] else None,
    )


def photo_assessment(item: BodyPhotoAssessment) -> PhotoAssessment:
    """Map a ``body`` photo assessment to the insights DTO (English codes, the range ordered low to high)."""
    return PhotoAssessment(
        day=item.day,
        reference_day=item.reference_day,
        body_fat_from_pct=min(item.kfa_von, item.kfa_bis),
        body_fat_to_pct=max(item.kfa_von, item.kfa_bis),
        direction=DIRECTIONS[item.richtung],
        recommendation=RECOMMENDATIONS[item.empfehlung],
        reason=item.begruendung,
    )


def maintenance_estimate(avg_intake_kcal: float, trend_change_kg: float, days: int) -> float:
    """Return the actual maintenance in kcal per day from the intake and the change of the trend weight.

    What was eaten above maintenance went into the body: ``intake - Δtrend × 7700 / days``. The ``goals`` module
    (a future adaptive budget) should reuse this function instead of computing it again.

    Args:
        avg_intake_kcal: Average intake per day in the period.
        trend_change_kg: Change of the trend weight in the period (negative = lost).
        days: Length of the period in days (between the two trend points).

    Raises:
        ValueError: If ``days`` is not positive.
    """
    if days <= 0:
        raise ValueError("days must be positive")
    return avg_intake_kcal - trend_change_kg * KCAL_PER_KG / days


def resolve_range(start: date | None, end: date | None, today: date) -> tuple[date | None, date]:
    """Validate a statistics range: ``end`` defaults to and is capped at today, ``start`` stays ``None``.

    Raises:
        ValidationFailedError: If ``start`` is after ``end`` or the range is longer than :data:`MAX_STATS_DAYS`.
    """
    last = min(end or today, today)
    if start is not None:
        if start > last:
            raise ValidationFailedError(
                Text(
                    "The start of the period is after its end (or after today).",
                    "Der Anfang des Zeitraums liegt nach dem Ende (oder nach heute).",
                )
            )
        if (last - start).days + 1 > MAX_STATS_DAYS:
            raise ValidationFailedError(
                Text(
                    f"At most {MAX_STATS_DAYS} days at once.", f"Höchstens {MAX_STATS_DAYS} Tage auf einmal."
                )
            )
    return start, last


def week_spans(start: date, end: date) -> Iterator[tuple[date, date, date]]:
    """Yield ``(monday, first, last)`` for every week touching the range; first/last are clipped to the range."""
    monday = monday_of(start)
    while monday <= end:
        yield monday, max(monday, start), min(monday + timedelta(days=6), end)
        monday += timedelta(days=7)


def _average(values: Sequence[float], digits: int) -> float | None:
    return round(sum(values) / len(values), digits) if values else None


def _total(day: DayTotals, code: str) -> float:
    return day.totals.get(code, 0.0)


def protein_reached(day: DayTotals) -> bool:
    """Whether a logged day reached its protein budget."""
    return day.entry_count > 0 and _total(day, "protein") >= day.budget.protein


def nutrition_days(totals: Sequence[DayTotals]) -> list[StatsNutritionDay]:
    """The daily series: kcal and macros against the budget of each day."""
    return [
        StatsNutritionDay(
            day=day.day,
            logged=day.entry_count > 0,
            kcal=round(_total(day, "kcal")),
            protein=round(_total(day, "protein"), 1),
            carbs=round(_total(day, "carbs"), 1),
            fat=round(_total(day, "fat"), 1),
            kcal_budget=day.budget.kcal,
            protein_budget=day.budget.protein,
        )
        for day in totals
    ]


def nutrition_weeks(totals: Sequence[DayTotals]) -> list[StatsNutritionWeek]:
    """The weekly series: averages of the logged days per week (``totals`` is one contiguous range)."""
    if not totals:
        return []
    by_day = {day.day: day for day in totals}
    weeks: list[StatsNutritionWeek] = []
    for monday, first, last in week_spans(totals[0].day, totals[-1].day):
        days = [by_day[first + timedelta(days=offset)] for offset in range((last - first).days + 1)]
        logged = [day for day in days if day.entry_count > 0]
        weeks.append(
            StatsNutritionWeek(
                week_start=monday,
                days=len(days),
                days_logged=len(logged),
                protein_goal_days=sum(protein_reached(day) for day in logged),
                avg_kcal=_average([_total(day, "kcal") for day in logged], 0),
                avg_kcal_budget=_average([day.budget.kcal for day in days], 0),
                avg_protein=_average([_total(day, "protein") for day in logged], 1),
                avg_carbs=_average([_total(day, "carbs") for day in logged], 1),
                avg_fat=_average([_total(day, "fat") for day in logged], 1),
            )
        )
    return weeks


def macro_split(protein_g: float, carbs_g: float, fat_g: float) -> MacroSplit | None:
    """Return the kcal shares of the macros in percent (``None`` when they give no kcal)."""
    kcal = {
        "protein": protein_g * KCAL_PER_GRAM["protein"],
        "carbs": carbs_g * KCAL_PER_GRAM["carbs"],
        "fat": fat_g * KCAL_PER_GRAM["fat"],
    }
    total = sum(kcal.values())
    if total <= 0:
        return None
    return MacroSplit(
        protein_pct=round(kcal["protein"] / total * 100, 1),
        carbs_pct=round(kcal["carbs"] / total * 100, 1),
        fat_pct=round(kcal["fat"] / total * 100, 1),
    )


def micro_averages(logged: Sequence[DayTotals], language: Language) -> list[MicroAverage]:
    """Average per logged day of every nutrient with a DGE reference (empty without logged days).

    Args:
        logged: The logged days.
        language: Language of the nutrient names.
    """
    if not logged:
        return []
    result: list[MicroAverage] = []
    for info in NUTRIENTS:
        if info.reference is None:
            continue
        avg = sum(_total(day, info.code) for day in logged) / len(logged)
        result.append(
            MicroAverage(
                code=info.code,
                label=nutrient_label(info.code, language),
                unit=info.unit,
                group=info.group,
                reference=info.reference,
                upper_limit=info.upper_limit,
                avg=round(avg, 2),
                pct=round(avg / info.reference * 100),
                days_known=sum(info.code in day.totals for day in logged),
            )
        )
    return result


def body_days(points: Sequence[TrendPoint], start: date, end: date) -> list[StatsBodyDay]:
    """The daily series of the measured days inside the range."""
    return [
        StatsBodyDay(
            day=point.day,
            scale_kg=point.scale_kg,
            trend_kg=point.trend_kg,
            outlier=point.outlier,
            body_fat_pct=point.body_fat_pct,
            body_fat_trend_pct=point.body_fat_trend_pct,
        )
        for point in points
        if start <= point.day <= end
    ]


def body_weeks(points: Sequence[TrendPoint], start: date, end: date) -> list[StatsBodyWeek]:
    """The weekly series: trend change and rate per week (``points`` may start before the range)."""
    weeks: list[StatsBodyWeek] = []
    for monday, first, last in week_spans(start, end):
        change = weight_change(points, first, last)
        fat = [point.body_fat_trend_pct for point in points if first <= point.day <= last]
        fat = [value for value in fat if value is not None]
        weeks.append(
            StatsBodyWeek(
                week_start=monday,
                measurements=change.measurements,
                end_kg=change.end_kg,
                change_kg=change.change_kg,
                rate_kg_week=change.rate_kg_week,
                body_fat_trend_pct=fat[-1] if fat else None,
            )
        )
    return weeks


def maintenance_of(
    avg_kcal: float | None, days_logged: int, change: WeekWeight
) -> tuple[int | None, float | None]:
    """Return ``(trend_days, maintenance)`` of a period; the maintenance is ``None`` when the data is too thin."""
    if change.start_day is None or change.end_day is None or change.start_kg is None or change.end_kg is None:
        return None, None
    span = (change.end_day - change.start_day).days
    if avg_kcal is None or days_logged < MIN_LOGGED_DAYS_FOR_ESTIMATE or span < MIN_TREND_SPAN_DAYS:
        return (span or None), None
    return span, round(maintenance_estimate(avg_kcal, change.end_kg - change.start_kg, span))


def relation_days(totals: Sequence[DayTotals], points: Sequence[TrendPoint]) -> list[StatsRelationDay]:
    """The daily series: intake (``None`` when nothing was logged) and trend weight of measured days."""
    trend = {point.day: point.trend_kg for point in points}
    return [
        StatsRelationDay(
            day=day.day,
            kcal=round(_total(day, "kcal")) if day.entry_count > 0 else None,
            kcal_budget=day.budget.kcal,
            trend_kg=trend.get(day.day),
        )
        for day in totals
    ]


def relation_weeks(
    totals: Sequence[DayTotals], points: Sequence[TrendPoint], start: date, end: date
) -> list[StatsRelationWeek]:
    """The weekly series: intake, trend change and the actual maintenance per week."""
    by_day = {day.day: day for day in totals}
    weeks: list[StatsRelationWeek] = []
    for monday, first, last in week_spans(start, end):
        days = [
            by_day[day]
            for offset in range((last - first).days + 1)
            if (day := first + timedelta(days=offset)) in by_day
        ]
        logged = [day for day in days if day.entry_count > 0]
        avg_kcal = _average([_total(day, "kcal") for day in logged], 0)
        change = weight_change(points, first, last)
        trend_days, maintenance = maintenance_of(avg_kcal, len(logged), change)
        weeks.append(
            StatsRelationWeek(
                week_start=monday,
                days_logged=len(logged),
                avg_kcal=avg_kcal,
                avg_kcal_budget=_average([day.budget.kcal for day in days], 0),
                change_kg=change.change_kg,
                trend_days=trend_days,
                maintenance_kcal=maintenance,
            )
        )
    return weeks
