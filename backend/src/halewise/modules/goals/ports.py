# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``goals`` module: the only file other modules may import.

Ports change additively only (update the fake and the contract tests in the same commit).
"""

from typing import Protocol


class GoalService(Protocol):
    """Active goals and their progress."""
