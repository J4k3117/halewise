# SPDX-License-Identifier: AGPL-3.0-only

"""Speech recognition: role ``transcribe``, Whisper endpoints and :meth:`LLM.transcribe` (no network)."""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import respx
from httpx import AsyncClient

from halewise.core.errors import ValidationFailedError
from halewise.core.runtime import Runtime
from halewise.modules.llm.adapters.fake import FAKE_TRANSCRIPT, FakeReply, scripted_transcripts
from halewise.modules.llm.ports import (
    LLM,
    MAX_AUDIO_BYTES,
    ROLES,
    EndpointConfig,
    EndpointIn,
    EndpointKind,
    LLMUnavailable,
    RateLimited,
    RoleBindingIn,
)
from halewise.modules.llm.service import NO_TRANSCRIBER_MESSAGE, check_audio, default_transcribe_config

WHISPER_BASE = "http://whisper.test:8000/v1"


@pytest.fixture
async def reset_roles(runtime: Runtime) -> AsyncIterator[None]:
    """Put every role back to the default afterwards (the test database is shared by all tests)."""
    yield
    async with runtime.scope() as scope:
        for role in ROLES:
            await scope.service(LLM).set_role(role, RoleBindingIn())


async def test_demo_transcribes_with_the_fake(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        llm = scope.service(LLM)
        assert await llm.transcribe(b"audio", "audio/webm;codecs=opus") == FAKE_TRANSCRIPT
        status = await llm.status("transcribe")
    assert status.available is True
    assert status.model == "fake:fest"


async def test_fake_results_can_be_scripted(runtime: Runtime) -> None:
    replies = (FakeReply(text="Zwei Eier"), FakeReply(rate_limit_s=5), FakeReply(unavailable="kaputt"))
    async with runtime.scope() as scope:
        llm = scope.service(LLM)
        with scripted_transcripts(*replies):
            assert await llm.transcribe(b"audio", "audio/mp4") == "Zwei Eier"
            with pytest.raises(RateLimited):
                await llm.transcribe(b"audio", "audio/mp4")
            with pytest.raises(LLMUnavailable, match="kaputt"):
                await llm.transcribe(b"audio", "audio/mp4")


@pytest.mark.usefixtures("reset_roles")
async def test_a_bound_whisper_endpoint_transcribes(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        llm = scope.service(LLM)
        endpoint = await llm.create_endpoint(
            EndpointIn(name="Whisper", kind=EndpointKind.WHISPER, model="small", base_url=WHISPER_BASE)
        )
        await llm.set_role("transcribe", RoleBindingIn(endpoint_id=endpoint.id))
        with respx.mock:
            route = respx.post(f"{WHISPER_BASE}/audio/transcriptions").mock(
                return_value=httpx.Response(200, json={"text": "100 g Haferflocken gegessen"})
            )
            text = await llm.transcribe(b"audio", "audio/mp4", "de")
        assert text == "100 g Haferflocken gegessen"
        assert b'filename="audio.mp4"' in route.calls.last.request.content
        assert (await llm.status("transcribe")).model == "whisper:small"
        # the chat roles are not affected: no fallback in either direction
        assert (await llm.status("coach")).model == "fake:regeln"


@pytest.mark.usefixtures("reset_roles")
async def test_roles_only_take_matching_endpoint_kinds(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        llm = scope.service(LLM)
        whisper = await llm.create_endpoint(
            EndpointIn(name="Whisper", kind=EndpointKind.WHISPER, base_url=WHISPER_BASE)
        )
        chat = await llm.create_endpoint(
            EndpointIn(
                name="Ollama",
                kind=EndpointKind.OPENAI_COMPATIBLE,
                model="qwen3:14b",
                base_url="http://ollama:11434/v1",
            )
        )
        fake = await llm.create_endpoint(EndpointIn(name="Fake", kind=EndpointKind.FAKE))
        with pytest.raises(ValidationFailedError, match="role coach"):
            await llm.set_role("coach", RoleBindingIn(endpoint_id=whisper.id))
        with pytest.raises(ValidationFailedError, match="role transcribe"):
            await llm.set_role("transcribe", RoleBindingIn(endpoint_id=chat.id))
        assert (await llm.set_role("transcribe", RoleBindingIn(endpoint_id=fake.id))).endpoint_id == fake.id
        assert (await llm.set_role("fast", RoleBindingIn(endpoint_id=fake.id))).endpoint_id == fake.id


@pytest.mark.usefixtures("reset_roles")
async def test_api_whisper_endpoint_and_transcribe_role(client: AsyncClient) -> None:
    missing_url = await client.post("/api/llm/endpoints", json={"name": "W", "kind": "whisper"})
    assert missing_url.status_code == 422

    created = await client.post(
        "/api/llm/endpoints", json={"name": "Whisper", "kind": "whisper", "baseUrl": WHISPER_BASE}
    )
    assert created.status_code == 201, created.text
    endpoint = created.json()
    assert endpoint["kind"] == "whisper"

    roles = (await client.get("/api/llm/roles")).json()
    assert [item["role"] for item in roles] == ["coach", "fast", "transcribe"]

    bound = await client.put("/api/llm/roles/transcribe", json={"endpointId": endpoint["id"]})
    assert bound.json() == {"role": "transcribe", "endpointId": endpoint["id"]}
    wrong = await client.put("/api/llm/roles/coach", json={"endpointId": endpoint["id"]})
    assert wrong.status_code == 422

    status = (await client.get("/api/llm/status/transcribe")).json()
    assert status == {
        "role": "transcribe",
        "available": True,
        "model": "whisper:Systran/faster-whisper-small",
        "detail": None,
    }


@pytest.mark.parametrize(
    ("audio", "mime", "match"),
    [
        (b"", "audio/webm", "empty"),
        (b"x" * (MAX_AUDIO_BYTES + 1), "audio/webm", "too large"),
        (b"x", "image/png", "image/png"),
        (b"x", "", "unknown"),
    ],
)
def test_check_audio_rejects_bad_recordings(audio: bytes, mime: str, match: str) -> None:
    with pytest.raises(ValidationFailedError, match=match):
        check_audio(audio, mime)


def test_check_audio_strips_parameters() -> None:
    assert check_audio(b"x", "Audio/WebM; codecs=opus") == "audio/webm"


async def test_bad_recordings_never_reach_the_model(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        with (
            scripted_transcripts(FakeReply(unavailable="should not be called")),
            pytest.raises(ValidationFailedError),
        ):
            await scope.service(LLM).transcribe(b"", "audio/webm")


def test_default_is_the_fake_in_demo(make_settings: Any) -> None:
    assert default_transcribe_config(make_settings()).kind is EndpointKind.FAKE


def test_default_whisper_from_the_options(make_settings: Any) -> None:
    settings = make_settings(
        profile="dev",
        modules={
            "llm": {"whisper_base_url": WHISPER_BASE, "whisper_model": "medium", "whisper_api_key": "k"}
        },
    )
    assert default_transcribe_config(settings) == EndpointConfig(
        endpoint_id="default", kind=EndpointKind.WHISPER, model="medium", base_url=WHISPER_BASE, api_key="k"
    )


def test_without_whisper_there_is_no_default(make_settings: Any) -> None:
    with pytest.raises(LLMUnavailable) as caught:
        default_transcribe_config(make_settings(profile="dev"))
    assert caught.value.text == NO_TRANSCRIBER_MESSAGE


def test_adapters_selection_wins(make_settings: Any) -> None:
    settings = make_settings(
        adapters={"llm.Transcriber": "whisper"}, modules={"llm": {"whisper_base_url": "u"}}
    )
    assert default_transcribe_config(settings).kind is EndpointKind.WHISPER
    with pytest.raises(LLMUnavailable, match="Unknown"):
        default_transcribe_config(make_settings(adapters={"llm.Transcriber": "nope"}))
