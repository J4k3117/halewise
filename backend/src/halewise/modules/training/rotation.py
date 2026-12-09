# SPDX-License-Identifier: AGPL-3.0-only

"""Which routine comes next in a plan (pure function)."""

from collections.abc import Sequence


def next_routine_id(routine_ids: Sequence[str], last_trained_id: str | None) -> str | None:
    """Return the routine after the one trained last, wrapping around at the end of the plan.

    Args:
        routine_ids: The plan's routines in their order.
        last_trained_id: Routine of the most recently finished workout of this plan (``None``: none yet, or it
            was deleted).

    Returns:
        The next routine's ID; the first routine if nothing (known) was trained; ``None`` for an empty plan.
    """
    if not routine_ids:
        return None
    if last_trained_id is None or last_trained_id not in routine_ids:
        return routine_ids[0]
    index = list(routine_ids).index(last_trained_id)
    return routine_ids[(index + 1) % len(routine_ids)]
