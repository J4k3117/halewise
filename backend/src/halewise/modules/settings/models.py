# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``settings`` module (prefixed ``settings_``; no foreign keys to other modules)."""

from typing import Any

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, UpdatedAt


class SettingsValues(Base):
    """One group of user settings as JSON: ``general`` (language) now, one row per module later."""

    __tablename__ = "settings_values"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    values: Mapped[dict[str, Any]]
    updated_at: Mapped[UpdatedAt]
