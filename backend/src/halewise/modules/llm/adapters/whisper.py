# SPDX-License-Identifier: AGPL-3.0-only

"""``llm.Transcriber`` adapter ``whisper``: speech recognition over ``POST <base_url>/audio/transcriptions``.

Speaks the OpenAI transcription API, as served by self-hosted Whisper servers (speaches, faster-whisper-server)
and OpenAI itself. The recording goes as multipart ``file`` (named ``audio.<extension>`` after its media type, so the
server picks the right decoder for WebM/Opus from Chrome and MP4/AAC from Safari) with ``model``, ``language`` and
``response_format=json``; the answer is ``{"text": "…"}`` (plain text is accepted too).

Base URL example: ``http://whisper:8000/v1``.
"""

from typing import Final

import httpx

from halewise.core.clock import Clock
from halewise.core.config import Settings
from halewise.core.i18n import Text
from halewise.core.registry import adapter
from halewise.modules.llm.adapters.common import base_mime, llm_options
from halewise.modules.llm.ports import (
    AUDIO_TYPES,
    PORT_TRANSCRIBER,
    EndpointConfig,
    LLMUnavailable,
    RateLimited,
)

DEFAULT_MODEL: Final = "Systran/faster-whisper-small"
"""Model used when neither the endpoint nor ``[modules.llm] whisper_model`` names one."""

DEFAULT_TIMEOUT_S: Final = 120.0


def audio_filename(mime: str) -> str:
    """Return the upload's file name for a media type (``audio/mp4`` -> ``audio.mp4``; unknown: ``audio.bin``)."""
    return f"audio.{AUDIO_TYPES.get(base_mime(mime), 'bin')}"


@adapter(PORT_TRANSCRIBER, "whisper")
class WhisperTranscriber:
    """Speech recognition behind an OpenAI-compatible transcription API.

    Args:
        config: Endpoint (``base_url``, optional ``model`` and API key).
        settings: Process settings (``[modules.llm] whisper_model``, ``whisper_timeout_s``).
        clock: Unused.

    Raises:
        LLMUnavailable: If the endpoint has no base URL.
    """

    def __init__(
        self, config: EndpointConfig, *, settings: Settings | None = None, clock: Clock | None = None
    ) -> None:
        del clock
        if not config.base_url:
            raise LLMUnavailable(
                Text(
                    "The Whisper endpoint has no base URL (e.g. http://whisper:8000/v1).",
                    "Der Whisper-Endpunkt hat keine Basis-URL (z. B. http://whisper:8000/v1).",
                )
            )
        options = {**llm_options(settings), **config.options}
        self._base = config.base_url.rstrip("/")
        self._model = config.model or str(options.get("whisper_model") or DEFAULT_MODEL)
        self._key = config.api_key
        self._timeout_s = float(options.get("whisper_timeout_s", DEFAULT_TIMEOUT_S))

    @property
    def name(self) -> str:
        """``whisper:<model>``."""
        return f"whisper:{self._model}"

    async def transcribe(self, audio: bytes, mime: str, language: str = "de") -> str:
        """Upload the recording and return the recognized text."""
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        files = {"file": (audio_filename(mime), audio, base_mime(mime))}
        data = {"model": self._model, "language": language, "response_format": "json"}
        timeout = httpx.Timeout(self._timeout_s, connect=min(10.0, self._timeout_s))
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                response = await client.post(
                    f"{self._base}/audio/transcriptions", files=files, data=data, headers=headers
                )
        except httpx.HTTPError as exc:
            name = type(exc).__name__
            raise LLMUnavailable(
                Text(
                    f"Speech recognition at {self._base} is not reachable ({name}).",
                    f"Spracherkennung unter {self._base} nicht erreichbar ({name}).",
                )
            ) from exc
        return _text(response)


_GARBLED: Final = Text(
    "Speech recognition sent an answer that cannot be read.",
    "Die Spracherkennung hat eine unverständliche Antwort geschickt.",
)


def _text(response: httpx.Response) -> str:
    """Return the text of a transcription response.

    Raises:
        RateLimited: On HTTP 429.
        LLMUnavailable: On a rejected key, another error status or an unexpected body.
    """
    if response.status_code == 429:
        raise RateLimited(
            Text(
                "Speech recognition reports too many requests.",
                "Die Spracherkennung meldet zu viele Anfragen.",
            ),
            retry_after_s=_retry_after(response),
        )
    if response.status_code in (401, 403):
        raise LLMUnavailable(
            Text("Speech recognition rejects the API key.", "Die Spracherkennung lehnt den API-Schlüssel ab.")
        )
    if response.status_code >= 400:
        detail = f"{response.status_code}: {response.text[:200]}"
        raise LLMUnavailable(Text(f"Speech recognition error {detail}", f"Spracherkennungs-Fehler {detail}"))
    if not response.headers.get("content-type", "").startswith("application/json"):
        return response.text.strip()
    try:
        text = response.json()["text"]
    except (ValueError, KeyError, TypeError) as exc:
        raise LLMUnavailable(_GARBLED) from exc
    if not isinstance(text, str):
        raise LLMUnavailable(_GARBLED)
    return text.strip()


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None
