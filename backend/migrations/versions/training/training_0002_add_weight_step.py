# SPDX-License-Identifier: AGPL-3.0-only

"""add weight step to routine exercises

Revision ID: training_0002
Revises: training_0001
Create Date: 2026-11-02 23:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "training_0002"
down_revision: str | Sequence[str] | None = "training_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.add_column(
        "training_routine_exercises",
        sa.Column("weight_step_kg", sa.Float(), server_default="2.5", nullable=False),
    )


def downgrade() -> None:
    """Revert this revision."""
    op.drop_column("training_routine_exercises", "weight_step_kg")
