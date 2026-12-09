# SPDX-License-Identifier: AGPL-3.0-only

"""Withings: login with state, encrypted tokens, import of weights without duplicates (HTTP mocked with respx)."""

import random
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from asgi_lifespan import LifespanManager
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from halewise.app import create_app
from halewise.core.clock import FrozenClock
from halewise.core.config import ALL_MODULES, Settings
from halewise.core.crypto import decrypt_secret
from halewise.core.errors import UnavailableError, ValidationFailedError
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, Scope, build_runtime
from halewise.modules.body.ports import BodyService
from halewise.modules.integrations.adapters.withings import API_URL, _group_weights
from halewise.modules.integrations.models import WithingsAccount
from halewise.modules.integrations.ports import WithingsService

OPTIONS = {
    "withings_client_id": "client-1",
    "withings_client_secret": "secret-1",
    "withings_redirect_uri": "https://halewise.test/api/integrations/withings/callback",
}


@pytest.fixture
def clock() -> FrozenClock:
    """A random day in 2060-2069 (weights of other tests are elsewhere)."""
    return FrozenClock(datetime(2060, 1, 1, 9, 0, tzinfo=UTC) + timedelta(days=random.randrange(3650)))


async def _scope(settings: Settings, clock: FrozenClock) -> AsyncIterator[Scope]:
    specs = load_modules(ALL_MODULES)
    import_adapter_modules(specs)
    runtime: Runtime = build_runtime(settings, specs, clock=clock)
    try:
        async with runtime.sessions() as session:
            yield Scope(runtime=runtime, session=session)
            await session.rollback()  # the account table has one row: leave nothing behind
    finally:
        await runtime.aclose()


@pytest.fixture
async def scope(
    make_settings: Callable[..., Settings], database_url: str, clock: FrozenClock
) -> AsyncIterator[Scope]:
    settings = make_settings(
        database_url=database_url,
        secret_key=SecretStr(Fernet.generate_key().decode()),
        modules={"integrations": OPTIONS},
    )
    async for item in _scope(settings, clock):
        yield item


@pytest.fixture
async def unconfigured(
    make_settings: Callable[..., Settings], database_url: str, clock: FrozenClock
) -> AsyncIterator[Scope]:
    async for item in _scope(make_settings(database_url=database_url), clock):
        yield item


def ok(body: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json={"status": 0, "body": body})


def tokens(access: str = "access-1", refresh: str = "refresh-1") -> httpx.Response:
    return ok({"access_token": access, "refresh_token": refresh, "expires_in": 10800, "userid": "42"})


def groups(clock: FrozenClock, *items: tuple[int, int, int]) -> httpx.Response:
    """Measure groups of (grpid, hours ago, weight in grams)."""
    now = clock.now()
    return ok(
        {
            "measuregrps": [
                {
                    "grpid": grpid,
                    "date": int((now - timedelta(hours=hours)).timestamp()),
                    "category": 1,
                    "measures": [
                        {"value": grams, "type": 1, "unit": -3},
                        {"value": 215, "type": 6, "unit": -1},
                    ],
                }
                for grpid, hours, grams in items
            ],
            "more": 0,
        }
    )


async def connect(service: WithingsService, router: respx.MockRouter) -> None:
    router.post(f"{API_URL}/v2/oauth2").mock(return_value=tokens())
    url = (await service.connect_url()).url
    state = parse_qs(urlparse(url).query)["state"][0]
    await service.complete("code-1", state)


async def test_without_configuration_nothing_can_connect(unconfigured: Scope) -> None:
    service = unconfigured.service(WithingsService)
    status = await service.status()
    assert (status.configured, status.connected) == (False, False)
    with pytest.raises(UnavailableError, match="not set up") as error:
        await service.connect_url()
    assert (error.value.detail_in("de") or "").startswith("Withings ist nicht eingerichtet")


async def test_login_checks_the_state_and_stores_the_tokens_encrypted(
    scope: Scope, clock: FrozenClock
) -> None:
    service = scope.service(WithingsService)
    url = urlparse((await service.connect_url()).url)
    query = parse_qs(url.query)
    assert (url.netloc, query["client_id"], query["scope"]) == (
        "account.withings.com",
        ["client-1"],
        ["user.metrics"],
    )
    assert query["redirect_uri"] == [OPTIONS["withings_redirect_uri"]]
    state = query["state"][0]

    with pytest.raises(ValidationFailedError):
        await service.complete("code-1", "wrong-state")

    with respx.mock() as router:
        route = router.post(f"{API_URL}/v2/oauth2").mock(return_value=tokens())
        await service.complete("code-1", state)
    sent = parse_qs(route.calls.last.request.content.decode())
    assert (sent["grant_type"], sent["code"], sent["client_secret"]) == (
        ["authorization_code"],
        ["code-1"],
        ["secret-1"],
    )

    account = await scope.session.scalar(select(WithingsAccount))
    assert account is not None
    assert "access-1" not in account.access_token_enc
    assert decrypt_secret(scope.settings, account.access_token_enc) == "access-1"
    assert (await service.status()).connected

    with pytest.raises(ValidationFailedError):  # a state works only once
        await service.complete("code-1", state)

    expired = parse_qs(urlparse((await service.connect_url()).url).query)["state"][0]
    clock.advance(minutes=11)
    with pytest.raises(ValidationFailedError):
        await service.complete("code-2", expired)


async def test_sync_imports_new_weights_once_and_refreshes_the_token(
    scope: Scope, clock: FrozenClock
) -> None:
    service = scope.service(WithingsService)
    base = random.randrange(10**9, 2 * 10**9)
    with respx.mock() as router:
        await connect(service, router)
        measure = router.post(f"{API_URL}/measure").mock(
            return_value=groups(clock, (base, 26, 82400), (base + 1, 2, 81900))
        )
        first = await service.sync()
        assert (first.imported, first.duplicates, first.error) == (2, 0, None)
        assert measure.calls.last.request.headers["Authorization"] == "Bearer access-1"
        assert "lastupdate" not in parse_qs(measure.calls.last.request.content.decode())

        second = await service.sync()  # Withings sends the same groups again
        assert (second.imported, second.duplicates) == (0, 0)
        assert "lastupdate" in parse_qs(measure.calls.last.request.content.decode())

        clock.advance(hours=4)  # the access token (3 h) has expired
        refresh = router.post(f"{API_URL}/v2/oauth2").mock(return_value=tokens("access-2", "refresh-2"))
        measure.mock(return_value=groups(clock, (base + 2, 1, 81500)))
        third = await service.sync()
    assert third.imported == 1
    assert parse_qs(refresh.calls.last.request.content.decode())["grant_type"] == ["refresh_token"]
    assert measure.calls.last.request.headers["Authorization"] == "Bearer access-2"

    start = (clock.now() - timedelta(days=3)).date()
    weights = [
        w for w in await scope.service(BodyService).list_weights(start=start) if w.source == "withings"
    ]
    assert sorted(w.weight_kg for w in weights) == [81.5, 81.9, 82.4]
    assert {w.body_fat_pct for w in weights} == {21.5}  # the fat ratio of the same measure group
    assert parse_qs(measure.calls.last.request.content.decode())["meastypes"] == ["1,6"]
    assert (await service.status()).imported >= 3


def test_fat_ratio_belongs_to_the_weight_of_its_group() -> None:
    date = int(datetime(2060, 1, 1, tzinfo=UTC).timestamp())
    with_fat = _group_weights(
        {
            "grpid": 1,
            "date": date,
            "measures": [{"value": 182, "type": 6, "unit": -1}, {"value": 80500, "type": 1, "unit": -3}],
        }
    )
    assert [(w.weight_kg, w.body_fat_pct) for w in with_fat] == [(80.5, 18.2)]
    implausible_fat = _group_weights(
        {
            "grpid": 2,
            "date": date,
            "measures": [{"value": 80500, "type": 1, "unit": -3}, {"value": 95, "type": 6, "unit": 0}],
        }
    )
    assert [(w.weight_kg, w.body_fat_pct) for w in implausible_fat] == [(80.5, None)]
    assert _group_weights({"grpid": 3, "date": date, "measures": [{"value": 18, "type": 6, "unit": 0}]}) == []


async def test_a_failed_fetch_is_reported_and_kept_as_last_error(scope: Scope) -> None:
    service = scope.service(WithingsService)
    with respx.mock() as router:
        await connect(service, router)
        router.post(f"{API_URL}/measure").mock(return_value=httpx.Response(200, json={"status": 401}))
        result = await service.sync()
    assert result.imported == 0
    assert result.error is not None
    assert "connect again" in result.error
    assert (await service.status()).last_error == result.error


async def test_a_failed_fetch_is_reported_in_german(scope: Scope) -> None:
    scope.use_language("de")
    service = scope.service(WithingsService)
    with respx.mock() as router:
        await connect(service, router)
        router.post(f"{API_URL}/measure").mock(side_effect=httpx.ConnectError("down"))
        result = await service.sync()
    assert result.error == "Withings ist gerade nicht erreichbar."
    assert (await service.status()).last_error == result.error


async def test_disconnect_forgets_the_tokens(scope: Scope) -> None:
    service = scope.service(WithingsService)
    with respx.mock() as router:
        await connect(service, router)
    await service.disconnect()
    assert not (await service.status()).connected
    assert (await service.sync()).error == "Not connected to Withings."
    scope.use_language("de")
    assert (await service.sync()).error == "Nicht mit Withings verbunden."


async def test_the_callback_is_reachable_without_the_access_token(db_settings: Settings) -> None:
    app = create_app(db_settings.model_copy(update={"access_token": SecretStr("geheim")}))
    async with (
        LifespanManager(app) as manager,
        AsyncClient(transport=ASGITransport(app=manager.app), base_url="http://localhost") as http,
    ):
        status = await http.get("/api/integrations/withings")
        callback = await http.get(
            "/api/integrations/withings/callback", params={"code": "x", "state": "unknown"}
        )
    assert status.status_code == 401  # everything else still needs the token
    assert callback.status_code == 422
    assert "/settings?withings=error" in callback.text
    assert "The Withings login has expired or is invalid" in callback.text
    assert 'lang="en"' in callback.text


@pytest.mark.usefixtures("german")
async def test_the_callback_page_follows_the_language(db_settings: Settings) -> None:
    app = create_app(db_settings)
    async with (
        LifespanManager(app) as manager,
        AsyncClient(transport=ASGITransport(app=manager.app), base_url="http://localhost") as http,
    ):
        cancelled = await http.get("/api/integrations/withings/callback", params={"error": "access_denied"})
    assert cancelled.status_code == 400
    assert "Die Anmeldung bei Withings wurde abgebrochen." in cancelled.text
    assert "Weiter zu Halewise" in cancelled.text
    assert 'lang="de"' in cancelled.text
