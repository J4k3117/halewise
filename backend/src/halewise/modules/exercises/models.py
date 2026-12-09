# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``exercises`` module (prefixed ``exercises_``; no foreign keys to other modules)."""

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, CreatedAt, UUIDPk


class ExercisesExercise(Base):
    """One exercise: built-in (``slug`` set, loaded from the seed data) or custom."""

    __tablename__ = "exercises_exercises"

    id: Mapped[UUIDPk]
    slug: Mapped[str | None] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    primary_group: Mapped[str] = mapped_column(String(16), index=True)
    secondary_groups: Mapped[list[str]]
    equipment: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    custom: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[CreatedAt]
