# SPDX-License-Identifier: AGPL-3.0-only

"""Identifiers: UUIDv7 as strings (time-ordered, index friendly)."""

import uuid
from typing import Final

import uuid_utils

FIXTURE_EPOCH_MS: Final = 1_790_000_000_000
"""Timestamp (2026-09-21T14:13:20Z) used by :func:`fixed_id` unless another one is given."""


def new_id() -> str:
    """Return a new random UUIDv7 as a lowercase string."""
    return str(uuid_utils.uuid7())


def fixed_id(seq: int, *, unix_ms: int = FIXTURE_EPOCH_MS) -> str:
    """Return a deterministic, valid UUIDv7 for fixtures and tests.

    Args:
        seq: Sequence number; different numbers give different IDs (0 <= seq < 2**62).
        unix_ms: Millisecond timestamp encoded in the ID.

    Returns:
        A UUIDv7 string such as ``01a0c5f3-c800-7000-8000-000000000001``.

    Raises:
        ValueError: If an argument is out of range.
    """
    if not 0 <= seq < 2**62:
        raise ValueError("seq must be in [0, 2**62)")
    if not 0 <= unix_ms < 2**48:
        raise ValueError("unix_ms must fit into 48 bits")
    value = (unix_ms << 80) | (0x7 << 76) | (0b10 << 62) | seq
    return str(uuid.UUID(int=value))


def is_uuid(value: str) -> bool:
    """Return whether ``value`` is a canonical (lowercase, hyphenated) UUID string."""
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False
