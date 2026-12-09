# SPDX-License-Identifier: AGPL-3.0-only

"""Name matching for exercise search: case-, umlaut- and word-order-insensitive (pure functions)."""

import re
from difflib import SequenceMatcher
from typing import Final

_UMLAUTS: Final = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})
_NON_WORD: Final = re.compile(r"[^a-z0-9]+")

FUZZY_THRESHOLD: Final = 0.75
"""Minimum similarity (0..1) of a typo match in :func:`match_rank` with ``fuzzy=True``."""


def normalize(text: str) -> str:
    """Fold ``text`` for comparisons.

    Lowercase, umlauts and their spelled-out forms (``ä``/``ae`` → ``a``, ``ß`` → ``ss``), punctuation and
    hyphens become single spaces. Both sides of a comparison must be normalized.

    Example:
        >>> normalize("Schrägbank-Drücken (KH)")
        'schragbank drucken kh'
        >>> normalize("Schraegbankdruecken")
        'schragbankdrucken'
    """
    folded = text.lower().translate(_UMLAUTS)
    folded = folded.replace("ae", "a").replace("oe", "o").replace("ue", "u")
    return " ".join(_NON_WORD.sub(" ", folded).split())


def match_rank(query: str, name: str, *, fuzzy: bool = False) -> tuple[int, float] | None:
    """Rank how well ``name`` matches ``query`` (lower is better; ``None``: no match).

    Ranks: 0 exact, 1 prefix, 2 every query word occurs (in any order; also inside compound words), 3 (only with
    ``fuzzy``) similar spelling. The second element breaks ties (shorter names and closer spellings first).

    Args:
        query: What the user typed.
        name: Exercise name.
        fuzzy: Also accept typos (similarity of at least :data:`FUZZY_THRESHOLD`).
    """
    wanted = normalize(query)
    candidate = normalize(name)
    if not wanted:
        return (2, float(len(candidate)))
    if candidate == wanted:
        return (0, 0.0)
    if candidate.startswith(wanted):
        return (1, float(len(candidate)))
    compact = candidate.replace(" ", "")
    if all(word in candidate or word in compact for word in wanted.split()):
        return (2, float(len(candidate)))
    if not fuzzy:
        return None
    similarity = max(
        SequenceMatcher(None, wanted, candidate).ratio(),
        SequenceMatcher(None, wanted.replace(" ", ""), compact).ratio(),
    )
    if similarity < FUZZY_THRESHOLD:
        return None
    return (3, 1.0 - similarity)
