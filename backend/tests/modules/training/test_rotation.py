# SPDX-License-Identifier: AGPL-3.0-only

import pytest

from halewise.modules.training.rotation import next_routine_id

ROUTINES = ["upper-a", "lower-a", "upper-b", "lower-b"]


def test_empty_plan_has_no_next_routine() -> None:
    assert next_routine_id([], None) is None
    assert next_routine_id([], "upper-a") is None


def test_starts_with_the_first_routine() -> None:
    assert next_routine_id(ROUTINES, None) == "upper-a"


@pytest.mark.parametrize(
    ("last", "expected"),
    [("upper-a", "lower-a"), ("lower-a", "upper-b"), ("upper-b", "lower-b"), ("lower-b", "upper-a")],
)
def test_rotates_after_the_last_trained_routine(last: str, expected: str) -> None:
    assert next_routine_id(ROUTINES, last) == expected


def test_unknown_last_routine_restarts_at_the_first() -> None:
    assert next_routine_id(ROUTINES, "deleted") == "upper-a"


def test_single_routine_repeats() -> None:
    assert next_routine_id(["full-body"], "full-body") == "full-body"
