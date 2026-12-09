# SPDX-License-Identifier: AGPL-3.0-only

"""create withings tables

Revision ID: integrations_0001
Revises:
Create Date: 2026-11-10 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "integrations_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = ("integrations",)
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "integrations_withings",
        sa.Column("id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("userid", sa.String(length=64), nullable=False),
        sa.Column("access_token_enc", sa.Text(), nullable=False),
        sa.Column("refresh_token_enc", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column(
            "connected_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_integrations_withings")),
    )
    op.create_table(
        "integrations_oauth_states",
        sa.Column("state", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("state", name=op.f("pk_integrations_oauth_states")),
    )
    op.create_table(
        "integrations_withings_groups",
        sa.Column("grpid", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("grpid", name=op.f("pk_integrations_withings_groups")),
    )


def downgrade() -> None:
    """Revert this revision."""
    op.drop_table("integrations_withings_groups")
    op.drop_table("integrations_oauth_states")
    op.drop_table("integrations_withings")
