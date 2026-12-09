# SPDX-License-Identifier: AGPL-3.0-only

"""User settings: the UI language is stored server-side and readable for other modules."""

from httpx import AsyncClient
from sqlalchemy import delete

from halewise.core.runtime import Scope
from halewise.modules.settings.models import SettingsValues
from halewise.modules.settings.ports import DEFAULT_LANGUAGE, SettingsService, UserSettingsPatch

CSRF = {"X-Halewise": "1"}


async def test_language_defaults_to_english_until_chosen(db_scope: Scope) -> None:
    await db_scope.session.execute(delete(SettingsValues))
    service = db_scope.service(SettingsService)

    assert (await service.get()).language is None
    assert await service.language() == DEFAULT_LANGUAGE == "en"

    updated = await service.update(UserSettingsPatch(language="de"))
    assert updated.language == "de"
    assert await service.language() == "de"

    unchanged = await service.update(UserSettingsPatch())
    assert unchanged.language == "de"


async def test_language_survives_requests(client: AsyncClient) -> None:
    changed = await client.patch("/api/settings", json={"language": "de"}, headers=CSRF)
    assert changed.status_code == 200
    assert changed.json() == {"language": "de"}
    assert (await client.get("/api/settings")).json() == {"language": "de"}

    back = await client.patch("/api/settings", json={"language": "en"}, headers=CSRF)
    assert back.json() == {"language": "en"}
    assert (await client.get("/api/settings")).json() == {"language": "en"}


async def test_unknown_language_is_rejected(client: AsyncClient) -> None:
    response = await client.patch("/api/settings", json={"language": "fr"}, headers=CSRF)
    assert response.status_code == 422
