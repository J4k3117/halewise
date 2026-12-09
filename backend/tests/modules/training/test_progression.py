# SPDX-License-Identifier: AGPL-3.0-only

from hypothesis import given, settings
from hypothesis import strategies as st

from halewise.modules.training.prefill import SetPlan
from halewise.modules.training.progression import epley_1rm, estimated_1rm, suggest_weight, trend, volume

weights = st.floats(min_value=0.5, max_value=300, allow_nan=False).map(lambda value: round(value * 4) / 4)
reps = st.integers(min_value=1, max_value=30)
working = st.builds(SetPlan, weights, reps)
performances = st.lists(working, min_size=1, max_size=6)


def test_epley_examples() -> None:
    assert epley_1rm(100, 1) == 100
    assert epley_1rm(100, 10) == 100 * (1 + 10 / 30)
    assert epley_1rm(100, 0) == 0


@settings(deadline=None)  # a slow first example must not fail the test
@given(weights, reps, st.integers(min_value=1, max_value=10))
def test_epley_grows_with_weight_and_reps(weight: float, count: int, more: int) -> None:
    assert epley_1rm(weight, count + more) >= epley_1rm(weight, count)
    assert epley_1rm(weight + 2.5, count) > epley_1rm(weight, count)


@settings(deadline=None)  # a slow first example must not fail the test
@given(performances, performances)
def test_trend_is_antisymmetric(previous: list[SetPlan], latest: list[SetPlan]) -> None:
    forward = trend(previous, latest)
    backward = trend(latest, previous)
    assert forward is not None
    assert {forward, backward} in ({"up", "down"}, {"flat"})


@settings(deadline=None)  # a slow first example must not fail the test
@given(performances)
def test_more_weight_on_every_set_is_up(sets: list[SetPlan]) -> None:
    heavier = [SetPlan(item.weight_kg * 1.1 + 2.5, item.reps) for item in sets]
    assert trend(sets, heavier) == "up"
    assert trend(sets, sets) == "flat"


def test_trend_ignores_warmups_and_needs_both_performances() -> None:
    work = [SetPlan(60, 8), SetPlan(60, 8)]
    assert trend([], work) is None
    assert trend([SetPlan(20, 12, warmup=True)], work) is None
    # same strength, one more set: volume decides
    assert trend(work, [*work, SetPlan(60, 8)]) == "up"
    assert estimated_1rm([SetPlan(100, 10, warmup=True), SetPlan(60, 8)]) == epley_1rm(60, 8)


def test_volume_counts_reps_without_weight() -> None:
    assert volume([SetPlan(0, 10), SetPlan(0, 8)]) == 18
    assert volume([SetPlan(50, 10), SetPlan(0, 8)]) == 500


@settings(deadline=None)  # a slow first example must not fail the test
@given(performances, st.integers(min_value=1, max_value=30), st.sampled_from([1.0, 2.5, 5.0]))
def test_double_progression(sets: list[SetPlan], rep_max: int, step: float) -> None:
    suggestion = suggest_weight(sets, rep_max, step)
    if all(item.reps >= rep_max for item in sets):
        assert suggestion == round(max(item.weight_kg for item in sets) + step, 2)
    else:
        assert suggestion is None


def test_no_suggestion_without_weight_or_sets() -> None:
    assert suggest_weight([], 10, 2.5) is None
    assert suggest_weight([SetPlan(0, 12)], 10, 2.5) is None
    assert suggest_weight([SetPlan(60, 12), SetPlan(20, 5, warmup=True)], 10, 2.5) == 62.5
