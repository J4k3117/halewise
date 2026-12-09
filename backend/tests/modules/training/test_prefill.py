# SPDX-License-Identifier: AGPL-3.0-only

import pytest

from halewise.modules.training.prefill import SetPlan, format_kg, prefill_sets, summarize_sets


def test_without_history_uses_the_targets_at_zero_kg() -> None:
    assert prefill_sets([], target_sets=4, rep_min=6) == [SetPlan(0.0, 6)] * 4


def test_without_history_and_targets_uses_defaults() -> None:
    assert prefill_sets([], target_sets=None, rep_min=None) == [SetPlan(0.0, 8)] * 3


def test_copies_the_last_sets_including_warmups() -> None:
    last = [SetPlan(40.0, 10, warmup=True), SetPlan(60.0, 8), SetPlan(60.0, 8), SetPlan(60.0, 6)]
    assert prefill_sets(last, target_sets=3, rep_min=8) == last


@pytest.mark.parametrize(
    ("sets", "expected"),
    [
        ([SetPlan(60, 8)] * 3, "3×8 @ 60 kg"),
        ([SetPlan(62.5, 8), SetPlan(62.5, 8), SetPlan(62.5, 6)], "8/8/6 @ 62.5 kg"),
        ([SetPlan(60, 8), SetPlan(62.5, 6)], "8 @ 60 kg, 6 @ 62.5 kg"),
        ([SetPlan(0, 12)] * 3, "3×12"),
        ([SetPlan(20, 10, warmup=True), SetPlan(60, 8), SetPlan(60, 8)], "2×8 @ 60 kg"),
        ([SetPlan(20, 10, warmup=True)], "1×10 @ 20 kg"),
        ([], ""),
    ],
)
def test_summarize_sets(sets: list[SetPlan], expected: str) -> None:
    assert summarize_sets(sets, "en") == expected


def test_summarize_sets_in_german_uses_decimal_commas() -> None:
    assert summarize_sets([SetPlan(60, 8), SetPlan(62.5, 6)], "de") == "8 @ 60 kg, 6 @ 62,5 kg"
    assert summarize_sets([SetPlan(0, 12)] * 3, "de") == "3×12"


@pytest.mark.parametrize(
    ("value", "english", "german"),
    [(60.0, "60", "60"), (62.5, "62.5", "62,5"), (1.25, "1.25", "1,25"), (0.0, "0", "0")],
)
def test_format_kg(value: float, english: str, german: str) -> None:
    assert format_kg(value, "en") == english
    assert format_kg(value, "de") == german
