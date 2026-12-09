# SPDX-License-Identifier: AGPL-3.0-only

"""estimated entries: flag for entries whose amount and nutrients are (partly) estimated

Ingredients without a food (``food_id`` null, ``estimated`` true) live in the existing JSON column ``ingredients``
and need no schema change.

Revision ID: nutrition_0004
Revises: nutrition_0003
Create Date: 2026-11-13 23:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "nutrition_0004"
down_revision: str | Sequence[str] | None = "nutrition_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision (existing entries are not estimated)."""
    op.add_column(
        "nutrition_entries",
        sa.Column("estimated", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Revert this revision (estimated entries stay, only the flag is lost)."""
    op.drop_column("nutrition_entries", "estimated")
