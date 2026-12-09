# SPDX-License-Identifier: AGPL-3.0-only

"""budget history: one row per budget period (valid_from) instead of a single row

Revision ID: nutrition_0003
Revises: nutrition_0002
Create Date: 2026-11-13 22:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "nutrition_0003"
down_revision: str | Sequence[str] | None = "nutrition_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision (the existing budget becomes the first period, valid from its last change)."""
    op.add_column("nutrition_budgets", sa.Column("valid_from", sa.Date(), nullable=True))
    op.execute("UPDATE nutrition_budgets SET valid_from = (updated_at AT TIME ZONE 'UTC')::date")
    op.alter_column("nutrition_budgets", "valid_from", existing_type=sa.Date(), nullable=False)
    op.drop_constraint("pk_nutrition_budgets", "nutrition_budgets", type_="primary")
    op.drop_column("nutrition_budgets", "id")
    op.create_primary_key("pk_nutrition_budgets", "nutrition_budgets", ["valid_from"])


def downgrade() -> None:
    """Revert this revision (only the newest period is kept as the single budget row)."""
    op.execute(
        "DELETE FROM nutrition_budgets WHERE valid_from < (SELECT max(valid_from) FROM nutrition_budgets)"
    )
    op.drop_constraint("pk_nutrition_budgets", "nutrition_budgets", type_="primary")
    op.add_column("nutrition_budgets", sa.Column("id", sa.Integer(), autoincrement=False, nullable=True))
    op.execute("UPDATE nutrition_budgets SET id = 1")
    op.alter_column("nutrition_budgets", "id", existing_type=sa.Integer(), nullable=False)
    op.create_primary_key("pk_nutrition_budgets", "nutrition_budgets", ["id"])
    op.drop_column("nutrition_budgets", "valid_from")
