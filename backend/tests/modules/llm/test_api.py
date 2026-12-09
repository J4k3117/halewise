# SPDX-License-Identifier: AGPL-3.0-only

"""Endpoint storage, role bindings and model resolution of the llm module."""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from asgi_lifespan import LifespanManager
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select

from halewise.app import create_app
from halewise.core.config import Settings
from halewise.core.runtime import Runtime
from halewise.modules.llm.models import LlmEndpoint
from halewise.modules.llm.ports import LLM, EndpointConfig, EndpointIn, EndpointKind, LLMUnavailable
from halewise.modules.llm.service import default_config

CSRF = {"X-Halewise": "1"}


@pytest.fixture
async def keyed_client(db_settings: Settings) -> AsyncIterator[AsyncClient]:
    """App client with a ``secret_key`` (API keys can be stored)."""
    settings = db_settings.model_copy(update={"secret_key": SecretStr(Fernet.generate_key().decode())})
    app = create_app(settings)
    async with (
        LifespanManager(app) as manager,
        AsyncClient(transport=ASGITransport(app=manager.app), base_url="http://localhost") as http,
    ):
        yield http


async def test_endpoint_crud_and_role_binding(keyed_client: AsyncClient, db_settings: Settings) -> None:
    created = await keyed_client.post(
        "/api/llm/endpoints",
        json={
            "name": "Ollama",
            "kind": "openai_compatible",
            "model": "qwen3:14b",
            "baseUrl": "http://o/v1",
            "apiKey": "geheim",
        },
    )
    assert created.status_code == 201, created.text
    endpoint = created.json()
    assert endpoint["hasApiKey"] is True
    assert "apiKey" not in endpoint

    listed = (await keyed_client.get("/api/llm/endpoints")).json()
    assert endpoint["id"] in [item["id"] for item in listed]

    bound = await keyed_client.put("/api/llm/roles/coach", json={"endpointId": endpoint["id"]})
    assert bound.json() == {"role": "coach", "endpointId": endpoint["id"]}
    roles = (await keyed_client.get("/api/llm/roles")).json()
    assert {"role": "fast", "endpointId": None} in roles

    status = (await keyed_client.get("/api/llm/status/fast")).json()
    assert status["available"] is True
    assert status["model"] == "openai_compatible:qwen3:14b"

    patched = await keyed_client.patch(
        f"/api/llm/endpoints/{endpoint['id']}", json={"apiKey": "", "model": "llama3"}
    )
    assert patched.json()["hasApiKey"] is False
    assert patched.json()["model"] == "llama3"

    deleted = await keyed_client.delete(f"/api/llm/endpoints/{endpoint['id']}", headers=CSRF)
    assert deleted.status_code == 204
    roles = (await keyed_client.get("/api/llm/roles")).json()
    assert {"role": "coach", "endpointId": None} in roles
    assert (await keyed_client.get("/api/llm/status/coach")).json()["model"] == "fake:regeln"


async def test_api_keys_are_stored_encrypted(runtime: Runtime) -> None:
    key = Fernet.generate_key().decode()
    runtime.settings = runtime.settings.model_copy(update={"secret_key": SecretStr(key)})
    async with runtime.scope() as scope:
        endpoint = await scope.service(LLM).create_endpoint(
            EndpointIn(
                name="Anbieter",
                kind=EndpointKind.OPENAI_COMPATIBLE,
                model="qwen3:14b",
                base_url="https://llm.example/v1",
                api_key="key-geheim",
            )
        )
    async with runtime.scope() as scope:
        row = (await scope.session.scalars(select(LlmEndpoint).where(LlmEndpoint.id == endpoint.id))).one()
    assert row.api_key_enc is not None
    assert "key-geheim" not in row.api_key_enc
    assert Fernet(key.encode()).decrypt(row.api_key_enc.encode()).decode() == "key-geheim"


async def test_keys_need_a_secret_key(client: AsyncClient) -> None:
    response = await client.post(
        "/api/llm/endpoints",
        json={
            "name": "X",
            "kind": "openai_compatible",
            "model": "m",
            "baseUrl": "https://llm.example/v1",
            "apiKey": "k",
        },
    )
    assert response.status_code == 503
    assert "HALEWISE_SECRET_KEY" in response.json()["detail"]


async def test_openai_endpoints_need_url_and_model(client: AsyncClient) -> None:
    response = await client.post("/api/llm/endpoints", json={"name": "X", "kind": "openai_compatible"})
    assert response.status_code == 422


def test_default_is_the_fake_in_demo(make_settings: Any) -> None:
    assert default_config(make_settings()).kind is EndpointKind.FAKE


def test_default_is_an_openai_compatible_server_when_configured(make_settings: Any) -> None:
    settings = make_settings(
        profile="dev",
        modules={"llm": {"openai_base_url": "http://ollama:11434/v1", "openai_model": "qwen3:14b"}},
    )
    assert default_config(settings) == EndpointConfig(
        endpoint_id="default",
        kind=EndpointKind.OPENAI_COMPATIBLE,
        model="qwen3:14b",
        base_url="http://ollama:11434/v1",
    )


def test_without_configuration_there_is_no_default(make_settings: Any) -> None:
    with pytest.raises(LLMUnavailable, match="No language model"):
        default_config(make_settings(profile="dev"))


async def test_status_explains_a_missing_model(runtime: Runtime) -> None:
    runtime.settings = runtime.settings.model_copy(update={"profile": "dev"})
    async with runtime.scope() as scope:
        status = await scope.service(LLM).status("coach")
    assert not status.available
    assert status.detail is not None
    assert "Settings → AI models" in status.detail
    assert "HALEWISE_MODULES__LLM__OPENAI_BASE_URL" in status.detail
    assert "openai_base_url" in status.detail


def test_adapters_selection_picks_an_open_model(make_settings: Any) -> None:
    settings = make_settings(
        profile="dev",
        adapters={"llm.ChatModel": "openai_compatible"},
        modules={"llm": {"openai_base_url": "http://ollama:11434/v1", "openai_model": "qwen3:14b"}},
    )
    config = default_config(settings)
    assert config.kind is EndpointKind.OPENAI_COMPATIBLE
    assert config.base_url == "http://ollama:11434/v1"
    assert config.model == "qwen3:14b"
