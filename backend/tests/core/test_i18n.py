# SPDX-License-Identifier: AGPL-3.0-only

"""Backend texts in the user's language: helpers, the scope's language and localized problem details."""

from collections.abc import AsyncIterator

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from halewise.app import create_app
from halewise.core.config import Settings
from halewise.core.errors import NotFoundError
from halewise.core.i18n import Text, as_language, decimal, plural, tr
from halewise.core.runtime import Runtime, Scope


def test_text_picks_the_language() -> None:
    text = Text("Weight logged", "Gewicht eingetragen")
    assert text.get("en") == "Weight logged"
    assert text.get("de") == "Gewicht eingetragen"
    assert str(text) == "Weight logged"
    assert tr("de", "yes", "ja") == "ja"
    assert tr("en", "yes", "ja") == "yes"


def test_numbers_use_the_decimal_separator_of_the_language() -> None:
    assert decimal(82.44, "en") == "82.4"
    assert decimal(82.44, "de") == "82,4"
    assert decimal(3, "de", 0) == "3"
    assert plural(1, "set", "sets") == "set"
    assert plural(2, "set", "sets") == "sets"
    assert as_language("de") == "de"
    assert as_language("fr") == "en"


def test_errors_keep_english_for_logs_and_both_texts_for_responses() -> None:
    error = NotFoundError(Text("Not here.", "Nicht da."))
    assert str(error) == "Not here."
    assert error.detail == "Not here."
    assert error.detail_in("de") == "Nicht da."
    plain = NotFoundError("upstream says no")
    assert plain.detail_in("de") == "upstream says no"
    assert NotFoundError().detail_in("de") is None


async def test_scope_language_defaults_to_english(db_scope: Scope) -> None:
    assert await db_scope.language() == "en"


@pytest.mark.usefixtures("german")
async def test_scope_language_follows_the_setting(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        assert await scope.language() == "de"
        scope.use_language("en")
        assert await scope.language() == "en"


async def test_scope_language_falls_back_to_english_without_database(offline_scope: Scope) -> None:
    assert await offline_scope.language() == "en"


@pytest.fixture
async def error_client(db_settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(db_settings)

    async def fail() -> None:
        raise NotFoundError(Text("This item does not exist.", "Das gibt es nicht."))

    app.add_api_route("/api/test-i18n-error", fail)
    async with (
        LifespanManager(app) as manager,
        AsyncClient(transport=ASGITransport(app=manager.app), base_url="http://localhost") as http,
    ):
        yield http


async def test_problem_detail_is_english_by_default(error_client: AsyncClient) -> None:
    response = await error_client.get("/api/test-i18n-error")
    assert response.status_code == 404
    assert response.json()["detail"] == "This item does not exist."


@pytest.mark.usefixtures("german")
async def test_problem_detail_is_german_when_chosen(error_client: AsyncClient) -> None:
    response = await error_client.get("/api/test-i18n-error")
    assert response.json()["detail"] == "Das gibt es nicht."
    invalid = await error_client.patch("/api/settings", json={"language": "fr"}, headers={"X-Halewise": "1"})
    assert invalid.json()["detail"] == "Die Anfrage passt nicht zum erwarteten Format."
