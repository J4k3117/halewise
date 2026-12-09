# SPDX-License-Identifier: AGPL-3.0-only

"""Prefilling a new workout from the last time and summarizing sets (pure functions)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from halewise.core.i18n import Language

DEFAULT_SETS: Final = 3
"""Sets of an exercise without target and without history."""
DEFAULT_REPS: Final = 8
"""Repetitions of an exercise without target and without history."""


@dataclass(frozen=True, slots=True)
class SetPlan:
    """Weight, repetitions and warm-up flag of one set (logged or planned)."""

    weight_kg: float
    reps: int
    warmup: bool = False


def prefill_sets(last: Sequence[SetPlan], target_sets: int | None, rep_min: int | None) -> list[SetPlan]:
    """Return the sets a new workout starts with for one exercise.

    Args:
        last: The completed sets of the most recent workout with this exercise (empty: never done).
        target_sets: Planned number of sets (routine), if any.
        rep_min: Lower end of the planned repetition range, if any.

    Returns:
        A copy of the last sets (same weights, reps and warm-ups); without history ``target_sets`` sets of
        ``rep_min`` repetitions at 0 kg.
    """
    if last:
        return [SetPlan(item.weight_kg, item.reps, item.warmup) for item in last]
    count = target_sets if target_sets is not None and target_sets > 0 else DEFAULT_SETS
    reps = rep_min if rep_min is not None and rep_min > 0 else DEFAULT_REPS
    return [SetPlan(0.0, reps) for _ in range(count)]


def format_kg(value: float, language: Language) -> str:
    """Format a weight without needless decimals in the language's number format (``60``, ``62.5`` / ``62,5``)."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",") if language == "de" else text


def summarize_sets(sets: Sequence[SetPlan], language: Language) -> str:
    """Summarize sets for "Last time: …".

    Warm-up sets are left out unless there is nothing else. Examples: ``3×8 @ 60 kg`` (all equal),
    ``8/8/6 @ 60 kg`` (same weight), ``8 @ 60 kg, 6 @ 62.5 kg`` (different weights), ``3×12`` (no weight).

    Args:
        sets: The sets to summarize.
        language: Language whose decimal separator the weights use.

    Returns:
        The summary; an empty string for no sets.
    """
    working = [item for item in sets if not item.warmup] or list(sets)
    if not working:
        return ""
    weights = {item.weight_kg for item in working}
    reps = [item.reps for item in working]
    if len(weights) == 1:
        weight = working[0].weight_kg
        suffix = f" @ {format_kg(weight, language)} kg" if weight > 0 else ""
        if len(set(reps)) == 1:
            return f"{len(working)}×{reps[0]}{suffix}"
        return "/".join(str(value) for value in reps) + suffix
    return ", ".join(
        f"{item.reps} @ {format_kg(item.weight_kg, language)} kg" if item.weight_kg > 0 else str(item.reps)
        for item in working
    )
