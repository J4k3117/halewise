# SPDX-License-Identifier: AGPL-3.0-only

"""Progression of an exercise between workouts: trend arrow and double progression (pure functions)."""

from collections.abc import Sequence
from typing import Final, Literal

from halewise.modules.training.prefill import SetPlan

type Trend = Literal["up", "flat", "down"]
"""Latest performance compared with the one before: better, about the same, worse."""

TREND_TOLERANCE: Final = 0.01
"""Relative change of the estimated 1RM (and then of the volume) that still counts as "flat"."""

DEFAULT_WEIGHT_STEP_KG: Final = 2.5
"""Weight added when the double progression is reached (per routine exercise, adjustable)."""


def working_sets(sets: Sequence[SetPlan]) -> list[SetPlan]:
    """Return the working sets (no warm-ups) with repetitions."""
    return [item for item in sets if not item.warmup and item.reps > 0]


def epley_1rm(weight_kg: float, reps: int) -> float:
    """Estimate the one-repetition maximum with Epley's formula ``w × (1 + reps / 30)``.

    Returns:
        The estimate; the weight itself for a single repetition, 0 for no repetitions.
    """
    if reps <= 0:
        return 0.0
    if reps == 1:
        return weight_kg
    return weight_kg * (1 + reps / 30)


def estimated_1rm(sets: Sequence[SetPlan]) -> float:
    """Return the best Epley estimate of the working sets (0 without working sets)."""
    return max((epley_1rm(item.weight_kg, item.reps) for item in working_sets(sets)), default=0.0)


def volume(sets: Sequence[SetPlan]) -> float:
    """Return the volume of the working sets: weight × reps, or the repetitions when no weight is used."""
    work = working_sets(sets)
    if any(item.weight_kg > 0 for item in work):
        return sum(item.weight_kg * item.reps for item in work)
    return float(sum(item.reps for item in work))


def _compare(latest: float, previous: float) -> Trend:
    larger = max(latest, previous)
    if larger <= 0:
        return "flat"
    change = (latest - previous) / larger  # relative to the larger value: symmetric in both directions
    if change > TREND_TOLERANCE:
        return "up"
    if change < -TREND_TOLERANCE:
        return "down"
    return "flat"


def trend(previous: Sequence[SetPlan], latest: Sequence[SetPlan]) -> Trend | None:
    """Compare the latest performance of an exercise with the previous one.

    The estimated 1RM decides; if it stays within :data:`TREND_TOLERANCE`, the volume decides.

    Returns:
        ``"up"``, ``"flat"`` or ``"down"``; ``None`` when one of them has no working sets.
    """
    if not working_sets(previous) or not working_sets(latest):
        return None
    by_strength = _compare(estimated_1rm(latest), estimated_1rm(previous))
    if by_strength != "flat":
        return by_strength
    return _compare(volume(latest), volume(previous))


def suggest_weight(latest: Sequence[SetPlan], rep_max: int, step_kg: float) -> float | None:
    """Double progression: once every working set reaches the top of the range, add ``step_kg``.

    Args:
        latest: Sets of the latest performance.
        rep_max: Upper end of the planned repetition range.
        step_kg: Weight step of the exercise.

    Returns:
        The heaviest working weight plus the step; ``None`` if a set fell short or no weight is used.
    """
    work = working_sets(latest)
    heaviest = max((item.weight_kg for item in work), default=0.0)
    if not work or heaviest <= 0 or any(item.reps < rep_max for item in work):
        return None
    return round(heaviest + step_kg, 2)
