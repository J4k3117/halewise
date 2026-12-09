# SPDX-License-Identifier: AGPL-3.0-only

from datetime import date, timedelta

from hypothesis import given
from hypothesis import strategies as st

from halewise.modules.body.trend import compute_trend, with_body_fat

START = date(2026, 1, 1)


def series(values: list[float]) -> list[tuple[date, float]]:
    return [(START + timedelta(days=index), value) for index, value in enumerate(values)]


def test_first_day_starts_the_trend() -> None:
    points = compute_trend(series([80.0]))
    assert points[0].trend_kg == 80.0


def test_several_measurements_per_day_are_averaged() -> None:
    points = compute_trend([(START, 80.0), (START, 81.0)])
    assert len(points) == 1
    assert points[0].scale_kg == 80.5


def test_trend_moves_slowly_towards_the_scale() -> None:
    points = compute_trend(series([80.0] * 10 + [79.0] * 3))
    assert 79.0 < points[-1].trend_kg < 80.0


def test_single_spike_is_damped_as_outlier() -> None:
    points = compute_trend(series([80.0, 80.2, 79.9, 80.1, 80.0, 80.1, 80.0, 83.5]))
    assert points[-1].outlier
    assert points[-1].trend_kg < 80.3


def test_gap_pulls_harder() -> None:
    daily = compute_trend([(START, 80.0), (START + timedelta(days=1), 79.0)])
    after_gap = compute_trend([(START, 80.0), (START + timedelta(days=10), 79.0)])
    assert after_gap[-1].trend_kg < daily[-1].trend_kg


@given(st.lists(st.floats(min_value=40, max_value=200), min_size=1, max_size=60))
def test_trend_stays_within_the_measured_range(values: list[float]) -> None:
    points = compute_trend(series(values))
    assert len(points) == len(values)
    for point in points:
        assert min(values) - 0.01 <= point.trend_kg <= max(values) + 0.01


def test_body_fat_is_smoothed_only_on_days_with_an_estimate() -> None:
    weights = compute_trend(series([80.0, 80.1, 79.9, 80.0]))
    fat = [(START, 22.0), (START, 23.0), (START + timedelta(days=2), 20.5)]
    points = with_body_fat(weights, fat)
    assert [point.body_fat_pct for point in points] == [22.5, None, 20.5, None]
    assert points[0].body_fat_trend_pct == 22.5
    smoothed = points[2].body_fat_trend_pct
    assert smoothed is not None
    assert 20.5 < smoothed < 22.5
    assert [point.trend_kg for point in points] == [point.trend_kg for point in weights]


def test_body_fat_spike_is_damped() -> None:
    values = [20.0, 20.4, 19.8, 20.2, 20.0, 20.1, 19.9, 26.0]
    points = with_body_fat(compute_trend(series([80.0] * len(values))), series(values))
    damped = points[-1].body_fat_trend_pct
    assert damped is not None
    assert damped < 20.3
