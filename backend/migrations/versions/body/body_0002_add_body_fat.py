# SPDX-License-Identifier: AGPL-3.0-only

"""add body fat to body weights

Revision ID: body_0002
Revises: body_0001
Create Date: 2026-11-13 23:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "body_0002"
down_revision: str | Sequence[str] | None = "body_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.add_column("body_weights", sa.Column("body_fat_pct", sa.Float(), nullable=True))


def downgrade() -> None:
    """Revert this revision."""
    op.drop_column("body_weights", "body_fat_pct")
