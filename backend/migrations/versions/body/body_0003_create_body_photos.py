# SPDX-License-Identifier: AGPL-3.0-only

"""create body photos

Revision ID: body_0003
Revises: body_0002
Create Date: 2026-11-13 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "body_0003"
down_revision: str | Sequence[str] | None = "body_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "body_photos",
        sa.Column("id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("pose", sa.String(length=8), nullable=False),
        sa.Column("media_id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("media_type", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_body_photos")),
        sa.UniqueConstraint("day", "pose", name=op.f("uq_body_photos_day_pose")),
    )


def downgrade() -> None:
    """Revert this revision."""
    op.drop_table("body_photos")
