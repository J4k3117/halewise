# SPDX-License-Identifier: AGPL-3.0-only

"""saved meals and meal entries

Revision ID: nutrition_0002
Revises: nutrition_0001
Create Date: 2026-11-04 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "nutrition_0002"
down_revision: str | Sequence[str] | None = "nutrition_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "nutrition_meals",
        sa.Column("id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("items", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_nutrition_meals")),
    )
    op.alter_column("nutrition_entries", "food_id", existing_type=sa.Uuid(as_uuid=False), nullable=True)
    op.add_column("nutrition_entries", sa.Column("saved_meal_id", sa.Uuid(as_uuid=False), nullable=True))
    op.add_column(
        "nutrition_entries", sa.Column("ingredients", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )


def downgrade() -> None:
    """Revert this revision (logged meals are removed, they have no food)."""
    op.execute("DELETE FROM nutrition_entries WHERE food_id IS NULL")
    op.drop_column("nutrition_entries", "ingredients")
    op.drop_column("nutrition_entries", "saved_meal_id")
    op.alter_column("nutrition_entries", "food_id", existing_type=sa.Uuid(as_uuid=False), nullable=False)
    op.drop_table("nutrition_meals")
