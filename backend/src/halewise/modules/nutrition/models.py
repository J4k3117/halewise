# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``nutrition`` module (prefixed ``nutrition_``; no foreign keys to other modules)."""

from datetime import date
from typing import Any

from sqlalchemy import Boolean, Date, Float, Index, String, Uuid, false
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, CreatedAt, UpdatedAt, UUIDPk


class DiaryEntryRow(Base):
    """One logged food: the amount plus a snapshot of name and nutrients."""

    __tablename__ = "nutrition_entries"
    __table_args__ = (
        Index("ix_nutrition_entries_day", "day"),
        Index("ix_nutrition_entries_food_id", "food_id"),
    )

    id: Mapped[UUIDPk]
    day: Mapped[date] = mapped_column(Date)
    meal: Mapped[str] = mapped_column(String(16))
    food_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False))
    """ID of a ``foods`` food (plain ID, no foreign key); ``None`` for a dish or an estimate without a food."""
    food_name: Mapped[str] = mapped_column(String(200))
    food_brand: Mapped[str | None] = mapped_column(String(200))
    amount_g: Mapped[float] = mapped_column(Float)
    serving_label: Mapped[str | None] = mapped_column(String(80))
    servings: Mapped[float | None] = mapped_column(Float)
    nutrients: Mapped[dict[str, Any]]
    """Nutrients of ``amount_g`` (snapshot at logging time)."""
    saved_meal_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False))
    """The saved meal this entry was logged from (plain ID; the meal may be changed or deleted later)."""
    ingredients: Mapped[list[Any] | None]
    """Snapshot of the dish's ingredients for this entry (food, name, grams, nutrients, estimated), for "explode"."""
    estimated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    """Amount and nutrients are (at least partly) estimated, e.g. from a photo."""
    created_at: Mapped[CreatedAt]


class SavedMealRow(Base):
    """A meal the user saved (e.g. "Night Oats"): ingredients with grams and a nutrient snapshot each."""

    __tablename__ = "nutrition_meals"

    id: Mapped[UUIDPk]
    name: Mapped[str] = mapped_column(String(100))
    items: Mapped[list[Any]]
    """``[{food_id, food_name, food_brand, amount_g, nutrients, estimated}]`` for one portion (the whole recipe)."""
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class BudgetRow(Base):
    """One budget period: the daily budget valid from ``valid_from`` until the next row's ``valid_from``.

    The earliest row also counts for the days before it (it was the budget in use when the history started).
    """

    __tablename__ = "nutrition_budgets"

    valid_from: Mapped[date] = mapped_column(Date, primary_key=True)
    kcal: Mapped[float] = mapped_column(Float)
    protein: Mapped[float] = mapped_column(Float)
    fat: Mapped[float] = mapped_column(Float)
    carbs: Mapped[float] = mapped_column(Float)
    updated_at: Mapped[UpdatedAt]
