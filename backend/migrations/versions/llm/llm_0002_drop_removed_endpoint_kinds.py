# SPDX-License-Identifier: AGPL-3.0-only

"""drop endpoints of removed kinds

Revision ID: llm_0002
Revises: llm_0001
Create Date: 2026-12-03 10:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "llm_0002"
down_revision: str | Sequence[str] | None = "llm_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Delete endpoints whose adapter no longer exists (their role bindings go with them, ON DELETE CASCADE)."""
    op.execute("DELETE FROM llm_endpoints WHERE kind NOT IN ('openai_compatible', 'whisper', 'fake')")


def downgrade() -> None:
    """Nothing to restore: the deleted endpoints cannot be recreated."""
