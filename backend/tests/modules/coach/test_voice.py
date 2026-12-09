# SPDX-License-Identifier: AGPL-3.0-only

"""Voice messages: availability and ``POST /api/coach/transcribe`` with the fake speech recognition."""

import base64

import pytest
from httpx import AsyncClient

from halewise.core.errors import ValidationFailedError
from halewise.modules.coach.voice import decode_audio_data_url
from halewise.modules.llm.adapters.fake import FAKE_TRANSCRIPT, FakeReply, scripted_transcripts
from halewise.modules.llm.ports import MAX_AUDIO_BYTES, LLMUnavailable, Transcriber
from halewise.modules.llm.service import LLMServiceImpl

AUDIO = b"\x1aE\xdf\xa3 fake opus"


def data_url(audio: bytes = AUDIO, mime: str = "audio/webm;codecs=opus") -> str:
    return f"data:{mime};base64,{base64.b64encode(audio).decode()}"


def test_decode_keeps_the_codec_parameters() -> None:
    assert decode_audio_data_url(data_url()) == (AUDIO, "audio/webm;codecs=opus")
    assert decode_audio_data_url(data_url(mime="audio/mp4")) == (AUDIO, "audio/mp4")


@pytest.mark.parametrize(
    ("url", "match"),
    [
        ("hallo", "data URL"),
        ("data:audio/webm,abc", "data URL"),
        ("data:audio/webm;base64,a", "data URL"),
        ("data:audio/webm;base64," + "A" * ((MAX_AUDIO_BYTES // 3 + 2) * 4), "too large"),
    ],
)
def test_decode_rejects_bad_urls(url: str, match: str) -> None:
    with pytest.raises(ValidationFailedError, match=match):
        decode_audio_data_url(url)


async def test_voice_is_available_in_demo(client: AsyncClient) -> None:
    response = await client.get("/api/coach/voice")
    assert response.status_code == 200
    assert response.json() == {"available": True, "detail": None}


async def test_transcribe_returns_the_text_of_the_fake(client: AsyncClient) -> None:
    response = await client.post("/api/coach/transcribe", json={"audio": data_url()})
    assert response.status_code == 200, response.text
    assert response.json() == {"text": FAKE_TRANSCRIPT}


async def test_transcribe_passes_the_language(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[bytes, str, str]] = []

    async def transcribe(self: LLMServiceImpl, audio: bytes, mime: str, language: str = "de") -> str:
        seen.append((audio, mime, language))
        return "Two eggs"

    monkeypatch.setattr(LLMServiceImpl, "transcribe", transcribe)
    response = await client.post(
        "/api/coach/transcribe", json={"audio": data_url(mime="audio/mp4"), "language": "en"}
    )
    assert response.json() == {"text": "Two eggs"}
    assert seen == [(AUDIO, "audio/mp4", "en")]


async def test_transcribe_does_not_touch_the_chat(client: AsyncClient) -> None:
    before = (await client.get("/api/coach/sessions")).json()
    await client.post("/api/coach/transcribe", json={"audio": data_url()})
    assert (await client.get("/api/coach/sessions")).json() == before


@pytest.mark.parametrize(
    "audio",
    [
        "data:audio/webm;base64,",  # empty recording
        data_url(mime="image/png"),  # no audio type
        "kein data url",
    ],
)
async def test_bad_recordings_are_rejected(client: AsyncClient, audio: str) -> None:
    with scripted_transcripts(FakeReply(unavailable="should not be called")):
        response = await client.post("/api/coach/transcribe", json={"audio": audio})
    assert response.status_code == 422, response.text


async def test_server_errors_become_problems(client: AsyncClient) -> None:
    with scripted_transcripts(FakeReply(unavailable="Whisper antwortet nicht"), FakeReply(rate_limit_s=7)):
        unavailable = await client.post("/api/coach/transcribe", json={"audio": data_url()})
        limited = await client.post("/api/coach/transcribe", json={"audio": data_url()})
    assert unavailable.status_code == 503
    assert "Whisper antwortet nicht" in unavailable.json()["detail"]
    assert limited.status_code == 429


async def test_voice_is_unavailable_without_speech_recognition(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def transcriber(self: LLMServiceImpl) -> Transcriber:
        raise LLMUnavailable("Spracherkennung ist nicht eingerichtet.")

    monkeypatch.setattr(LLMServiceImpl, "transcriber", transcriber)
    status = (await client.get("/api/coach/voice")).json()
    assert status == {"available": False, "detail": "Spracherkennung ist nicht eingerichtet."}
    response = await client.post("/api/coach/transcribe", json={"audio": data_url()})
    assert response.status_code == 503
