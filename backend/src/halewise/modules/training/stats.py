# SPDX-License-Identifier: AGPL-3.0-only

"""Training statistics from logged sets: per-exercise history, personal records, weekly totals (pure functions)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from halewise.modules.training.prefill import SetPlan
from halewise.modules.training.progression import epley_1rm, volume, working_sets


@dataclass(frozen=True, slots=True)
class SessionPoint:
    """One workout of an exercise: best set, estimated 1RM and volume of the working sets."""

    best_weight_kg: float
    best_reps: int
    estimated_1rm_kg: float
    volume_kg: float


def session_point(sets: Sequence[SetPlan]) -> SessionPoint | None:
    """Summarize the sets of one exercise in one workout.

    The best set is the heaviest working set (more repetitions win a tie); the 1RM is the best Epley estimate.

    Returns:
        ``None`` without working sets.
    """
    work = working_sets(sets)
    if not work:
        return None
    best = max(work, key=lambda item: (item.weight_kg, item.reps))
    return SessionPoint(
        best_weight_kg=best.weight_kg,
        best_reps=best.reps,
        estimated_1rm_kg=round(max(epley_1rm(item.weight_kg, item.reps) for item in work), 1),
        volume_kg=round(volume(work), 1),
    )


def week_start(day: date) -> date:
    """Return the Monday of the week of ``day``."""
    return day - timedelta(days=day.weekday())


def week_starts(today: date, weeks: int) -> list[date]:
    """Return the Mondays of the last ``weeks`` weeks up to the current one, oldest first."""
    current = week_start(today)
    return [current - timedelta(weeks=offset) for offset in range(weeks - 1, -1, -1)]


def tonnage(sets: Sequence[SetPlan]) -> float:
    """Return the moved load of the working sets (weight × reps; bodyweight sets count 0)."""
    return sum(item.weight_kg * item.reps for item in working_sets(sets))
