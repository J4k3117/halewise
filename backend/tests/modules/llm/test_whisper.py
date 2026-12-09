# SPDX-License-Identifier: AGPL-3.0-only

"""The Whisper adapter (OpenAI-compatible ``/audio/transcriptions``) with a mocked HTTP server (respx)."""

from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx

from halewise.modules.llm.adapters.whisper import DEFAULT_MODEL, WhisperTranscriber, audio_filename
from halewise.modules.llm.ports import EndpointConfig, EndpointKind, LLMUnavailable, RateLimited

BASE = "http://whisper.test:8000/v1"
URL = f"{BASE}/audio/transcriptions"
CONFIG = EndpointConfig(endpoint_id="w", kind=EndpointKind.WHISPER, model="small-de", base_url=BASE)
AUDIO = b"\x1aE\xdf\xa3 fake webm"


@pytest.fixture(autouse=True)
def mocked_http() -> Iterator[None]:
    with respx.mock:
        yield


def multipart(request: httpx.Request) -> str:
    """Return the request body as text (the multipart form)."""
    return request.content.decode("latin-1")


async def test_uploads_the_recording_as_multipart_form() -> None:
    route = respx.post(URL).mock(return_value=httpx.Response(200, json={"text": "  82,4 kg  "}))
    text = await WhisperTranscriber(CONFIG).transcribe(AUDIO, "audio/webm", "de")
    assert text == "82,4 kg"
    request = route.calls.last.request
    assert request.headers["content-type"].startswith("multipart/form-data")
    assert "authorization" not in request.headers
    body = multipart(request)
    assert 'name="file"; filename="audio.webm"' in body
    assert "Content-Type: audio/webm" in body
    assert AUDIO.decode("latin-1") in body
    assert 'name="model"\r\n\r\nsmall-de' in body
    assert 'name="language"\r\n\r\nde' in body
    assert 'name="response_format"\r\n\r\njson' in body


async def test_safari_mp4_and_codec_parameters() -> None:
    route = respx.post(URL).mock(return_value=httpx.Response(200, json={"text": "Hallo"}))
    model = WhisperTranscriber(CONFIG)
    await model.transcribe(AUDIO, "audio/mp4", "en")
    body = multipart(route.calls.last.request)
    assert 'filename="audio.mp4"' in body
    assert 'name="language"\r\n\r\nen' in body
    await model.transcribe(AUDIO, "audio/webm;codecs=opus")
    assert 'filename="audio.webm"' in multipart(route.calls.last.request)


async def test_sends_the_api_key() -> None:
    route = respx.post(URL).mock(return_value=httpx.Response(200, json={"text": "ok"}))
    config = EndpointConfig(endpoint_id="w", kind=EndpointKind.WHISPER, base_url=BASE, api_key="geheim")
    await WhisperTranscriber(config).transcribe(AUDIO, "audio/webm")
    assert route.calls.last.request.headers["authorization"] == "Bearer geheim"


async def test_plain_text_answers_are_accepted() -> None:
    respx.post(URL).mock(return_value=httpx.Response(200, text="Guten Morgen\n"))
    assert await WhisperTranscriber(CONFIG).transcribe(AUDIO, "audio/webm") == "Guten Morgen"


def test_model_defaults(make_settings: Any) -> None:
    bare = EndpointConfig(endpoint_id="w", kind=EndpointKind.WHISPER, base_url=BASE)
    assert WhisperTranscriber(bare).name == f"whisper:{DEFAULT_MODEL}"
    settings = make_settings(modules={"llm": {"whisper_model": "large-v3"}})
    assert WhisperTranscriber(bare, settings=settings).name == "whisper:large-v3"
    assert WhisperTranscriber(CONFIG, settings=settings).name == "whisper:small-de"


def test_needs_a_base_url() -> None:
    with pytest.raises(LLMUnavailable, match="base URL"):
        WhisperTranscriber(EndpointConfig(endpoint_id="w", kind=EndpointKind.WHISPER))


@pytest.mark.parametrize(
    ("response", "error", "match"),
    [
        (httpx.Response(429, headers={"retry-after": "30"}), RateLimited, "too many"),
        (httpx.Response(401), LLMUnavailable, "API key"),
        (httpx.Response(500, text="model not loaded"), LLMUnavailable, "500: model not loaded"),
        (httpx.Response(200, json={"segments": []}), LLMUnavailable, "cannot be read"),
        (httpx.Response(200, json={"text": 3}), LLMUnavailable, "cannot be read"),
    ],
)
async def test_errors(response: httpx.Response, error: type[Exception], match: str) -> None:
    respx.post(URL).mock(return_value=response)
    with pytest.raises(error, match=match) as caught:
        await WhisperTranscriber(CONFIG).transcribe(AUDIO, "audio/webm")
    if isinstance(caught.value, RateLimited):
        assert caught.value.retry_after_s == 30


async def test_unreachable_server() -> None:
    respx.post(URL).mock(side_effect=httpx.ConnectError("refused"))
    with pytest.raises(LLMUnavailable, match="not reachable"):
        await WhisperTranscriber(CONFIG).transcribe(AUDIO, "audio/webm")


def test_audio_filename() -> None:
    assert audio_filename("audio/x-m4a") == "audio.m4a"
    assert audio_filename("AUDIO/MPEG") == "audio.mp3"
    assert audio_filename("application/octet-stream") == "audio.bin"
