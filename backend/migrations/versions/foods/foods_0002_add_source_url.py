# SPDX-License-Identifier: AGPL-3.0-only

"""add source url to foods

Revision ID: foods_0002
Revises: foods_0001
Create Date: 2026-11-04 13:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "foods_0002"
down_revision: str | Sequence[str] | None = "foods_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.add_column("foods_foods", sa.Column("source_url", sa.String(length=500), nullable=True))


def downgrade() -> None:
    """Revert this revision."""
    op.drop_column("foods_foods", "source_url")
