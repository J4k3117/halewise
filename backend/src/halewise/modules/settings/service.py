# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.settings.ports.SettingsService`."""

from typing import Any, Final

from halewise.core.runtime import Scope
from halewise.modules.settings.models import SettingsValues
from halewise.modules.settings.ports import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    Language,
    UserSettings,
    UserSettingsPatch,
)

GENERAL_KEY: Final = "general"
"""Row of the app-wide settings in ``settings_values``."""


def _language(values: dict[str, Any]) -> Language | None:
    stored = values.get("language")
    for language in SUPPORTED_LANGUAGES:
        if stored == language:
            return language
    return None


class SettingsServiceImpl:
    """User settings backed by the ``settings_values`` table."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    async def _row(self) -> SettingsValues | None:
        return await self._scope.session.get(SettingsValues, GENERAL_KEY)

    async def get(self) -> UserSettings:
        """Return the stored settings (unset fields are ``None``)."""
        row = await self._row()
        return UserSettings(language=_language(row.values if row is not None else {}))

    async def update(self, patch: UserSettingsPatch) -> UserSettings:
        """Apply ``patch`` (omitted fields stay) and return the new settings."""
        changes = patch.model_dump(exclude_none=True, by_alias=False)
        row = await self._row()
        if row is None:
            row = SettingsValues(key=GENERAL_KEY, values={})
            self._scope.session.add(row)
        if changes:
            row.values = {**row.values, **changes}  # reassign: JSONB columns do not track in-place changes
        await self._scope.session.flush()
        return UserSettings(language=_language(row.values))

    async def language(self) -> Language:
        """Return the chosen UI language or :data:`DEFAULT_LANGUAGE`."""
        return (await self.get()).language or DEFAULT_LANGUAGE
