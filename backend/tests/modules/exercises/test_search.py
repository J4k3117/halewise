# SPDX-License-Identifier: AGPL-3.0-only

import pytest

from halewise.modules.exercises.search import match_rank, normalize


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Schrägbank-Drücken (KH)", "schragbank drucken kh"),
        ("Schraegbankdruecken", "schragbankdrucken"),
        ("  KLIMMZÜGE ", "klimmzuge"),
        ("Klimmzuege", "klimmzuge"),
        ("Fuß", "fuss"),
    ],
)
def test_normalize_folds_case_umlauts_and_punctuation(text: str, expected: str) -> None:
    assert normalize(text) == expected


def test_exact_match_beats_prefix_beats_words() -> None:
    exact = match_rank("Bankdrücken", "Bankdrücken")
    prefix = match_rank("Bankdrücken", "Bankdrücken Kurzhantel")
    words = match_rank("Bankdrücken", "Enges Bankdrücken")
    assert exact is not None
    assert prefix is not None
    assert words is not None
    assert exact < prefix < words


def test_words_match_in_any_order_and_inside_compound_words() -> None:
    assert match_rank("kurzhantel schrägbank", "Schrägbankdrücken Kurzhantel") is not None
    assert match_rank("druecken", "Bankdrücken") is not None
    assert match_rank("bankdrucken", "Bankdrücken") is not None


def test_no_match_without_fuzzy() -> None:
    assert match_rank("Bankdrüken", "Bankdrücken") is None
    assert match_rank("Kniebeuge", "Latziehen") is None


def test_fuzzy_tolerates_typos_but_not_unrelated_names() -> None:
    assert match_rank("Bankdrüken", "Bankdrücken", fuzzy=True) is not None
    assert match_rank("Latzihen", "Latziehen", fuzzy=True) is not None
    assert match_rank("Kniebeuge", "Latziehen", fuzzy=True) is None


def test_empty_query_matches_everything() -> None:
    assert match_rank("  ", "Crunches") is not None
