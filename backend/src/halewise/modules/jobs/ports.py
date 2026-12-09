# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``jobs`` module: the only file other modules may import.

Ports change additively only (update the fake and the contract tests in the same commit).
"""

from typing import Protocol


class JobQueue(Protocol):
    """Enqueue background jobs of other modules."""
