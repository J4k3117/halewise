# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``coach`` module (prefixed ``coach_``; no foreign keys to other modules)."""

from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, CreatedAt, UpdatedAt, UUIDPk


class CoachSessionRow(Base):
    """A chat session."""

    __tablename__ = "coach_sessions"
    __table_args__ = (Index("ix_coach_sessions_updated_at", "updated_at"),)

    id: Mapped[UUIDPk]
    title: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class CoachMessageRow(Base):
    """One message of a session in AI SDK ``UIMessage`` shape (JSON)."""

    __tablename__ = "coach_messages"
    __table_args__ = (
        UniqueConstraint("session_id", "position"),
        UniqueConstraint("session_id", "message_id"),
    )

    id: Mapped[UUIDPk]
    session_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("coach_sessions.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    message_id: Mapped[str] = mapped_column(String(100))
    """``UIMessage.id`` (client-generated for user messages)."""
    role: Mapped[str] = mapped_column(String(16))
    message: Mapped[dict[str, Any]]
    """The ``UIMessage`` as JSON (camelCase, without ``null`` fields)."""
    created_at: Mapped[CreatedAt]


class CoachReviewRow(Base):
    """A weekly review the coach wrote by itself (one per calendar week)."""

    __tablename__ = "coach_reviews"

    id: Mapped[UUIDPk]
    week: Mapped[str] = mapped_column(String(8), unique=True)
    """ISO calendar week, e.g. ``2026-W46``."""
    week_start: Mapped[date] = mapped_column(Date)
    """Monday of the reviewed week."""
    session_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("coach_sessions.id", ondelete="SET NULL"), nullable=True
    )
    """Chat session that holds the review (``None`` once the user deleted it; the week stays reviewed)."""
    summary: Mapped[str] = mapped_column(Text)
    """The short conclusion ("Fazit", 1-2 sentences) for the start page."""
    created_at: Mapped[CreatedAt]
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """When the user opened the review's session (``None``: the menu shows a dot)."""


class CoachReviewSettingsRow(Base):
    """When the weekly review is written (a single row with ``id = 1``; missing row = defaults)."""

    __tablename__ = "coach_review_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    weekday: Mapped[int] = mapped_column(Integer, default=6)
    """0 = Monday ... 6 = Sunday."""
    at: Mapped[time] = mapped_column(Time, default=time(19, 0))
    """Local time of the user."""
    updated_at: Mapped[UpdatedAt]
