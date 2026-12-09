# SPDX-License-Identifier: AGPL-3.0-only

"""Planned training volume per muscle group and its traffic-light rating (pure functions)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from halewise.modules.exercises.ports import MUSCLE_GROUPS, SECONDARY_GROUP_WEIGHT, VOLUME_LIMITS, MuscleGroup

type VolumeRating = Literal["low", "optimal", "high"]
"""Traffic light: too little (yellow), optimal (green), too much (red)."""

WEEK_MIN_SETS: Final = 10
"""Fewest optimal working sets per muscle group and week for most groups (see ``VOLUME_LIMITS``)."""
WEEK_MAX_SETS: Final = 20
"""Most optimal working sets per muscle group and week for most groups (see ``VOLUME_LIMITS``)."""
SESSION_MAX_SETS: Final = 10
"""Most working sets per muscle group in one session that count as optimal."""


@dataclass(frozen=True, slots=True)
class PlannedExercise:
    """One planned exercise: its muscle groups, sets and tonnage (weight × reps of all planned sets)."""

    primary: MuscleGroup
    secondary: Sequence[MuscleGroup]
    sets: int
    tonnage_kg: float


@dataclass(frozen=True, slots=True)
class GroupVolume:
    """Working sets and tonnage of one muscle group (secondary groups count half)."""

    group: MuscleGroup
    sets: float
    tonnage_kg: float


def group_volume(exercises: Iterable[PlannedExercise]) -> list[GroupVolume]:
    """Sum sets and tonnage per muscle group: the primary group counts fully, each secondary group half.

    Returns:
        The groups with sets, in the display order of :data:`MUSCLE_GROUPS`.
    """
    sets: dict[MuscleGroup, float] = {}
    tonnage: dict[MuscleGroup, float] = {}
    for exercise in exercises:
        weights: dict[MuscleGroup, float] = dict.fromkeys(exercise.secondary, SECONDARY_GROUP_WEIGHT)
        weights[exercise.primary] = 1.0
        for group, weight in weights.items():
            sets[group] = sets.get(group, 0.0) + exercise.sets * weight
            tonnage[group] = tonnage.get(group, 0.0) + exercise.tonnage_kg * weight
    return [
        GroupVolume(group, sets[group], round(tonnage.get(group, 0.0), 1))
        for group in MUSCLE_GROUPS
        if sets.get(group, 0.0) > 0
    ]


def rate_week(group: MuscleGroup, sets: float) -> VolumeRating:
    """Rate the working sets of a muscle group per week against its limits (mostly 10–20)."""
    low, high = VOLUME_LIMITS[group]
    if sets < low:
        return "low"
    if sets > high:
        return "high"
    return "optimal"


def rate_session(sets: float) -> VolumeRating:
    """Rate the working sets of a muscle group in one session (optimal: up to 10)."""
    return "high" if sets > SESSION_MAX_SETS else "optimal"


def planned_tonnage(target_sets: int, last_working: Sequence[tuple[float, int]]) -> float:
    """Planned tonnage of an exercise: the average weight × reps of its last working sets times the target sets.

    Returns:
        0 when the exercise was never done.
    """
    if not last_working:
        return 0.0
    average = sum(weight * reps for weight, reps in last_working) / len(last_working)
    return target_sets * average
