# SPDX-License-Identifier: AGPL-3.0-only

"""create body assessments

Revision ID: body_0004
Revises: body_0003
Create Date: 2026-11-14 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "body_0004"
down_revision: str | Sequence[str] | None = "body_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "body_assessments",
        sa.Column("id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("reference_day", sa.Date(), nullable=True),
        sa.Column("kfa_von", sa.Float(), nullable=False),
        sa.Column("kfa_bis", sa.Float(), nullable=False),
        sa.Column("richtung", sa.String(length=16), nullable=False),
        sa.Column("empfehlung", sa.String(length=16), nullable=False),
        sa.Column("begruendung", sa.String(length=1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_body_assessments")),
        sa.UniqueConstraint("day", name=op.f("uq_body_assessments_day")),
    )


def downgrade() -> None:
    """Revert this revision."""
    op.drop_table("body_assessments")
