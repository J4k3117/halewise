# SPDX-License-Identifier: AGPL-3.0-only

from hypothesis import given, settings
from hypothesis import strategies as st

from halewise.modules.exercises.ports import MUSCLE_GROUPS
from halewise.modules.training.volume import (
    PlannedExercise,
    group_volume,
    planned_tonnage,
    rate_session,
    rate_week,
)


def test_primary_counts_fully_secondary_half() -> None:
    bench = PlannedExercise("chest", ("triceps", "shoulders"), sets=4, tonnage_kg=2000)
    dips = PlannedExercise("triceps", ("chest",), sets=3, tonnage_kg=0)
    groups = {item.group: (item.sets, item.tonnage_kg) for item in group_volume([bench, dips])}
    assert groups == {
        "chest": (5.5, 2000.0),
        "shoulders": (2.0, 1000.0),
        "triceps": (5.0, 1000.0),
    }
    assert [item.group for item in group_volume([bench, dips])] == ["chest", "shoulders", "triceps"]


def test_ratings() -> None:
    assert [rate_week("chest", value) for value in (9.5, 10, 20, 20.5)] == [
        "low",
        "optimal",
        "optimal",
        "high",
    ]
    # smaller groups have their own targets; "optimal" only once the minimum is reached
    assert [rate_week("shoulders", value) for value in (3, 4, 12, 13)] == [
        "low",
        "optimal",
        "optimal",
        "high",
    ]
    assert [rate_week("lower_back", value) for value in (0, 3, 10, 11)] == [
        "low",
        "optimal",
        "optimal",
        "high",
    ]
    assert rate_week("adductors", 3) == "low"
    assert [rate_session(value) for value in (1, 10, 10.5)] == ["optimal", "optimal", "high"]


def test_planned_tonnage() -> None:
    assert planned_tonnage(3, []) == 0
    assert planned_tonnage(3, [(60, 8), (60, 6)]) == 3 * 420


@settings(deadline=None)  # a slow first example must not fail the test
@given(
    st.lists(
        st.builds(
            PlannedExercise,
            st.sampled_from(MUSCLE_GROUPS),
            st.lists(st.sampled_from(MUSCLE_GROUPS), max_size=3, unique=True),
            st.integers(min_value=1, max_value=10),
            st.floats(min_value=0, max_value=5000),
        ),
        max_size=12,
    )
)
def test_every_primary_set_is_counted(exercises: list[PlannedExercise]) -> None:
    total = sum(item.sets for item in group_volume(exercises))
    primary = sum(item.sets for item in exercises)
    assert total >= primary - 1e-9
    assert all(item.sets > 0 for item in group_volume(exercises))
