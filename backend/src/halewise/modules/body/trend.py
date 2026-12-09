# SPDX-License-Identifier: AGPL-3.0-only

"""Trend weight: time-aware exponential smoothing with outlier damping (pure functions, no I/O).

Scale weight jumps by a kilogram or more from day to day (water, salt, glycogen). The trend follows the scale
slowly: every measured day pulls it by ``alpha`` towards the day's mean, more after gaps
(``1 - (1 - alpha) ** days``). A day far away from the trend (more than :data:`OUTLIER_KG` and
:data:`OUTLIER_MADS` times the recent spread) counts only with :data:`OUTLIER_WEIGHT`.

The scale's body fat estimate gets the same smoothing (:func:`with_body_fat`).
"""

import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date
from typing import Final, NamedTuple

from halewise.modules.body.ports import TrendPoint

ALPHA: Final = 0.1
"""Daily smoothing factor (half-life about 6.6 days)."""
OUTLIER_KG: Final = 1.5
"""Minimum distance from the trend for a day to be considered an outlier."""
OUTLIER_MADS: Final = 3.0
"""Distance in median absolute deviations of the recent residuals."""
OUTLIER_WEIGHT: Final = 0.25
"""Share of the normal pull an outlier day gets."""
WINDOW: Final = 14
"""Number of recent residuals used for the spread."""
OUTLIER_FAT_PCT: Final = 2.0
"""Minimum distance (percentage points) from the body fat trend for a day to be considered an outlier."""


def daily_means(measurements: Iterable[tuple[date, float]]) -> list[tuple[date, float]]:
    """Average the measurements per day, sorted by day."""
    by_day: dict[date, list[float]] = defaultdict(list)
    for day, weight in measurements:
        by_day[day].append(weight)
    return [(day, statistics.fmean(values)) for day, values in sorted(by_day.items())]


class Smoothed(NamedTuple):
    """One measured day of a smoothed series."""

    day: date
    mean: float
    """Mean of the day's values."""
    trend: float
    outlier: bool


def smooth(
    measurements: Iterable[tuple[date, float]], *, alpha: float = ALPHA, outlier_min: float = OUTLIER_KG
) -> list[Smoothed]:
    """Smooth a daily series with time-aware exponential smoothing and outlier damping.

    Args:
        measurements: ``(day, value)`` pairs in any order; several per day are averaged.
        alpha: Daily smoothing factor in ``(0, 1]``.
        outlier_min: Minimum distance from the trend for a day to be considered an outlier.

    Returns:
        One entry per measured day, oldest first. The first day starts the trend at its value.
    """
    result: list[Smoothed] = []
    residuals: list[float] = []
    trend: float | None = None
    previous: date | None = None
    for day, value in daily_means(measurements):
        if trend is None or previous is None:
            trend = value
            result.append(Smoothed(day, value, trend, False))
            previous = day
            continue
        gap = max((day - previous).days, 1)
        pull = 1 - (1 - alpha) ** gap
        residual = value - trend
        outlier = _is_outlier(residual, residuals[-WINDOW:], outlier_min)
        if outlier:
            pull *= OUTLIER_WEIGHT
        trend += pull * residual
        residuals.append(residual)
        result.append(Smoothed(day, value, trend, outlier))
        previous = day
    return result


def compute_trend(measurements: Iterable[tuple[date, float]], *, alpha: float = ALPHA) -> list[TrendPoint]:
    """Return one trend point per measured day.

    Args:
        measurements: ``(day, weight_kg)`` pairs in any order; several per day are averaged.
        alpha: Daily smoothing factor in ``(0, 1]``.

    Returns:
        Trend points, oldest first. The first day starts the trend at its scale weight.
    """
    return [
        TrendPoint(
            day=item.day, scale_kg=round(item.mean, 2), trend_kg=round(item.trend, 2), outlier=item.outlier
        )
        for item in smooth(measurements, alpha=alpha)
    ]


def with_body_fat(
    points: Sequence[TrendPoint], measurements: Iterable[tuple[date, float]]
) -> list[TrendPoint]:
    """Add the day's body fat and its smoothed trend to the weight trend points.

    Body fat from a bioimpedance scale jumps with hydration, so it gets the same smoothing as the weight with
    :data:`OUTLIER_FAT_PCT` as the outlier distance. Days without a body fat estimate stay ``None``.

    Args:
        points: Weight trend points from :func:`compute_trend`.
        measurements: ``(day, body_fat_pct)`` pairs in any order; several per day are averaged.

    Returns:
        The points with ``body_fat_pct`` and ``body_fat_trend_pct`` filled where measured.
    """
    by_day = {item.day: item for item in smooth(measurements, outlier_min=OUTLIER_FAT_PCT)}
    result: list[TrendPoint] = []
    for point in points:
        fat = by_day.get(point.day)
        if fat is None:
            result.append(point)
            continue
        result.append(
            point.model_copy(
                update={"body_fat_pct": round(fat.mean, 2), "body_fat_trend_pct": round(fat.trend, 2)}
            )
        )
    return result


def _is_outlier(residual: float, recent: list[float], minimum: float) -> bool:
    if abs(residual) < minimum or len(recent) < 5:
        return False
    center = statistics.median(recent)
    mad = statistics.median(abs(value - center) for value in recent) or 0.1
    return abs(residual - center) > OUTLIER_MADS * mad


RATE_DAYS: Final = 14
"""Look-back of the weekly rate in days."""
RATE_MIN_DAYS: Final = 7
"""Shortest span of trend days that gives a rate."""


def weekly_rate(points: Sequence[TrendPoint], days: int = RATE_DAYS) -> float | None:
    """Change of the trend weight per week over the last ``days`` days.

    Compares the latest trend point with the oldest point inside the window.

    Returns:
        kg per week (negative = losing); ``None`` if the window spans fewer than :data:`RATE_MIN_DAYS` days.
    """
    if not points:
        return None
    latest = points[-1]
    window = [point for point in points if (latest.day - point.day).days <= days]
    oldest = window[0]
    span = (latest.day - oldest.day).days
    if span < RATE_MIN_DAYS:
        return None
    return round((latest.trend_kg - oldest.trend_kg) / span * 7, 2)
