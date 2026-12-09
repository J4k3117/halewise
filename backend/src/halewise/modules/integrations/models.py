# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``integrations`` module (prefixed ``integrations_``; no foreign keys to other modules)."""

from datetime import datetime

from sqlalchemy import BigInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, CreatedAt, UpdatedAt, UUIDPk


class WithingsAccount(Base):
    """The connected Withings account (at most one row: Halewise has one user)."""

    __tablename__ = "integrations_withings"

    id: Mapped[UUIDPk]
    userid: Mapped[str] = mapped_column(String(64))
    access_token_enc: Mapped[str] = mapped_column(Text)
    """OAuth access token, encrypted with ``HALEWISE_SECRET_KEY``."""
    refresh_token_enc: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime]
    last_sync_at: Mapped[datetime | None]
    last_error: Mapped[str | None] = mapped_column(String(500))
    connected_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class OAuthState(Base):
    """A pending OAuth login: the ``state`` sent to the provider (valid for minutes, used once)."""

    __tablename__ = "integrations_oauth_states"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[CreatedAt]


class WithingsGroup(Base):
    """A Withings measure group that was imported already (so it is never imported twice)."""

    __tablename__ = "integrations_withings_groups"

    grpid: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    imported_at: Mapped[CreatedAt]
