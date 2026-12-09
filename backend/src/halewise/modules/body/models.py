# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``body`` module (prefixed ``body_``; no foreign keys to other modules)."""

from datetime import date, datetime

from sqlalchemy import Date, Float, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, CreatedAt, UUIDPk


class BodyWeight(Base):
    """One scale weight measurement."""

    __tablename__ = "body_weights"
    __table_args__ = (Index("ix_body_weights_day", "day"),)

    id: Mapped[UUIDPk]
    measured_at: Mapped[datetime]
    day: Mapped[date] = mapped_column(Date)
    weight_kg: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(String(500))
    body_fat_pct: Mapped[float | None] = mapped_column(Float)
    """Body fat in percent as estimated by the scale (unreliable)."""
    created_at: Mapped[CreatedAt]


class BodyPhoto(Base):
    """A progress photo of one pose on one day (the image itself lives in the media store)."""

    __tablename__ = "body_photos"
    __table_args__ = (UniqueConstraint("day", "pose"),)

    id: Mapped[UUIDPk]
    day: Mapped[date] = mapped_column(Date)
    pose: Mapped[str] = mapped_column(String(8))
    """``front``, ``side`` or ``back``."""
    media_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    """ID of the image in the module's media namespace."""
    media_type: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[CreatedAt]


class BodyAssessment(Base):
    """A rough AI assessment of the progress photos of one day (a newer one of the same day replaces it)."""

    __tablename__ = "body_assessments"
    __table_args__ = (UniqueConstraint("day"),)

    id: Mapped[UUIDPk]
    day: Mapped[date] = mapped_column(Date)
    """Day of the assessed photos."""
    reference_day: Mapped[date | None] = mapped_column(Date)
    """Day of the comparison photos (``None`` without earlier photos)."""
    kfa_von: Mapped[float] = mapped_column(Float)
    kfa_bis: Mapped[float] = mapped_column(Float)
    richtung: Mapped[str] = mapped_column(String(16))
    """``besser``, ``gleich`` or ``schlechter``."""
    empfehlung: Mapped[str] = mapped_column(String(16))
    """``diaet_weiter``, ``halten``, ``aufbau`` or ``recomp``."""
    begruendung: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[CreatedAt]
