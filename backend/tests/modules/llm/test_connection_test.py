# SPDX-License-Identifier: AGPL-3.0-only

"""``POST /api/llm/endpoints/{id}/test``: a tiny request per endpoint, failures reported in the result."""

import json
import wave
from io import BytesIO
from typing import Any

import httpx
import pytest
import respx
from httpx import AsyncClient

from halewise.core.runtime import Runtime
from halewise.modules.llm.ports import LLM, EndpointIn, EndpointKind
from halewise.modules.llm.service import TEST_PROMPT, connection_timeout_s, silent_wav

CSRF = {"X-Halewise": "1"}
BASE = "http://ollama.test:11434/v1"


async def create(client: AsyncClient, **data: Any) -> str:
    response = await client.post("/api/llm/endpoints", json={"name": "Test", **data})
    assert response.status_code == 201, response.text
    endpoint_id: str = response.json()["id"]
    return endpoint_id


@respx.mock
async def test_a_streaming_chat_server_answers(client: AsyncClient) -> None:
    chunks = [{"choices": [{"delta": {"content": c}}]} for c in ("OK", " und noch mehr")]
    body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
    route = respx.post(f"{BASE}/chat/completions").mock(
        return_value=httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode())
    )
    endpoint_id = await create(client, kind="openai_compatible", model="qwen3:14b", baseUrl=BASE)

    result = (await client.post(f"/api/llm/endpoints/{endpoint_id}/test", headers=CSRF)).json()

    assert result["ok"] is True
    assert result["model"] == "openai_compatible:qwen3:14b"
    assert result["reply"] == "OK"
    assert result["latencyMs"] >= 0
    sent = json.loads(route.calls[0].request.content)
    assert sent["messages"][-1] == {"role": "user", "content": TEST_PROMPT}
    assert "tools" not in sent


@respx.mock
async def test_an_unreachable_server_is_reported_not_raised(client: AsyncClient) -> None:
    respx.post(f"{BASE}/chat/completions").mock(side_effect=httpx.ConnectError("refused"))
    endpoint_id = await create(client, kind="openai_compatible", model="qwen3:14b", baseUrl=BASE)

    response = await client.post(f"/api/llm/endpoints/{endpoint_id}/test", headers=CSRF)

    assert response.status_code == 200
    result = response.json()
    assert result["ok"] is False
    assert "not reachable" in result["detail"]


@respx.mock
async def test_a_read_timeout_explains_slow_hardware(client: AsyncClient) -> None:
    respx.post(f"{BASE}/chat/completions").mock(side_effect=httpx.ReadTimeout("slow"))
    endpoint_id = await create(client, kind="openai_compatible", model="qwen3.5:4b", baseUrl=BASE)

    result = (await client.post(f"/api/llm/endpoints/{endpoint_id}/test", headers=CSRF)).json()

    assert result["ok"] is False
    assert result["detail"].startswith("No answer within")
    assert "thinking model" in result["detail"]
    assert "the chat may still work" in result["detail"]


def test_the_test_waits_as_long_as_a_request(make_settings: Any) -> None:
    assert connection_timeout_s(None, EndpointKind.OPENAI_COMPATIBLE) == 180
    assert connection_timeout_s(None, EndpointKind.WHISPER) == 120
    settings = make_settings(modules={"llm": {"openai_timeout_s": 600, "whisper_timeout_s": 30}})
    assert connection_timeout_s(settings, EndpointKind.OPENAI_COMPATIBLE) == 600
    assert connection_timeout_s(settings, EndpointKind.WHISPER) == 30


@pytest.mark.parametrize("kind", [EndpointKind.OPENAI_COMPATIBLE, EndpointKind.WHISPER])
def test_test_timeout_s_overrides_the_request_timeout(make_settings: Any, kind: EndpointKind) -> None:
    settings = make_settings(modules={"llm": {"openai_timeout_s": 600, "test_timeout_s": 45}})
    assert connection_timeout_s(settings, kind) == 45


@respx.mock
async def test_a_missing_model_shows_the_server_message(client: AsyncClient) -> None:
    respx.post(f"{BASE}/chat/completions").mock(
        return_value=httpx.Response(
            404, json={"error": {"message": 'model "llama9" not found, try pulling it first'}}
        )
    )
    endpoint_id = await create(client, kind="openai_compatible", model="llama9", baseUrl=BASE)

    result = (await client.post(f"/api/llm/endpoints/{endpoint_id}/test", headers=CSRF)).json()

    assert result["ok"] is False
    assert "try pulling it first" in result["detail"]


@respx.mock
async def test_speech_recognition_gets_a_short_silence(client: AsyncClient) -> None:
    route = respx.post("http://whisper.test/v1/audio/transcriptions").mock(
        return_value=httpx.Response(200, json={"text": ""})
    )
    endpoint_id = await create(client, kind="whisper", baseUrl="http://whisper.test/v1")

    result = (await client.post(f"/api/llm/endpoints/{endpoint_id}/test", headers=CSRF)).json()

    assert result == {
        "ok": True,
        "model": "whisper:Systran/faster-whisper-small",
        "latencyMs": result["latencyMs"],
        "reply": "",
        "detail": None,
    }
    assert b"audio.wav" in route.calls[0].request.content


async def test_the_fake_answers_and_unknown_endpoints_are_404(runtime: Runtime, client: AsyncClient) -> None:
    async with runtime.scope() as scope:
        endpoint = await scope.service(LLM).create_endpoint(EndpointIn(name="Demo", kind=EndpointKind.FAKE))
    async with runtime.scope() as scope:
        result = await scope.service(LLM).test_endpoint(endpoint.id)
    assert result.ok
    assert result.model is not None
    assert result.model.startswith("fake:")
    assert result.reply

    missing = await client.post("/api/llm/endpoints/00000000-0000-0000-0000-000000000000/test", headers=CSRF)
    assert missing.status_code == 404


def test_silent_wav_is_half_a_second_of_16_khz_mono() -> None:
    with wave.open(BytesIO(silent_wav())) as recording:
        assert recording.getnchannels() == 1
        assert recording.getframerate() == 16_000
        assert recording.getnframes() == 8_000
