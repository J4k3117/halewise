# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``settings`` module: the only file other modules may import.

Ports change additively only (update the fake and the contract tests in the same commit).
"""

from typing import Final, Protocol

from halewise.contracts.base import ContractModel
from halewise.core.i18n import DEFAULT_LANGUAGE, LANGUAGES, Language

__all__ = [
    "DEFAULT_LANGUAGE",
    "SUPPORTED_LANGUAGES",
    "Language",
    "SettingsService",
    "UserSettings",
    "UserSettingsPatch",
]

SUPPORTED_LANGUAGES: Final[tuple[Language, ...]] = LANGUAGES
"""All UI languages, the default first (``Language`` and ``DEFAULT_LANGUAGE`` come from ``halewise.core.i18n``)."""


class UserSettings(ContractModel):
    """The app-wide user settings."""

    language: Language | None = None
    """UI language; ``None`` until it was chosen (the app then follows the browser language, else English)."""


class UserSettingsPatch(ContractModel):
    """A change of the user settings; omitted fields stay as they are."""

    language: Language | None = None
    """New UI language (``None``/omitted: unchanged)."""


class SettingsService(Protocol):
    """Read and write the user settings."""

    async def get(self) -> UserSettings:
        """Return the stored settings (unset fields are ``None``)."""
        ...

    async def update(self, patch: UserSettingsPatch) -> UserSettings:
        """Apply ``patch`` and return the new settings."""
        ...

    async def language(self) -> Language:
        """Return the UI language, :data:`DEFAULT_LANGUAGE` while none was chosen (for texts the backend writes)."""
        ...
