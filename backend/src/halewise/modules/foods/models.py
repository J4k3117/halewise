# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``foods`` module (prefixed ``foods_``; no foreign keys to other modules)."""

from typing import Any

from sqlalchemy import Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, CreatedAt, UpdatedAt, UUIDPk


class FoodRow(Base):
    """A food: cached from a source (Open Food Facts, USDA, fake) or created by the user (``custom``)."""

    __tablename__ = "foods_foods"
    __table_args__ = (
        UniqueConstraint("source", "source_id"),
        Index("ix_foods_foods_barcode", "barcode"),
    )

    id: Mapped[UUIDPk]
    source: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[str] = mapped_column(String(64))
    """ID in the source; custom foods use their own ID."""
    barcode: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(200))
    brand: Mapped[str | None] = mapped_column(String(200))
    nutrients: Mapped[dict[str, Any]]
    """Code -> amount per 100 g."""
    servings: Mapped[list[Any]]
    """``[{"label": ..., "grams": ...}]``."""
    image_url: Mapped[str | None] = mapped_column(String(500))
    source_url: Mapped[str | None] = mapped_column(String(500))
    """Web page the values of a custom food were taken from."""
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
