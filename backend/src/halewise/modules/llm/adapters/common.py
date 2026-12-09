# SPDX-License-Identifier: AGPL-3.0-only

"""Helpers shared by the llm adapters: options from ``halewise.toml`` and media types.

Options live in ``[modules.llm]``::

    [modules.llm]
    openai_base_url = "http://ollama:11434/v1"  # default chat model (roles "coach" and "fast")
    openai_model = "qwen3:14b"
    openai_api_key = ""  # only for servers that need one
    openai_timeout_s = 180
    openai_stream = true  # stream chat answers (false: plain requests, e.g. behind a buffering proxy)
    test_timeout_s = 300  # longest wait of "Test connection" (default: the request timeout above)
    whisper_base_url = "http://whisper:8000/v1"  # default speech recognition (role "transcribe")
    whisper_model = "Systran/faster-whisper-small"
    whisper_timeout_s = 120
"""

from typing import Any

from halewise.core.config import Settings


def llm_options(settings: Settings | None) -> dict[str, Any]:
    """Return ``[modules.llm]`` from ``halewise.toml`` (empty without settings)."""
    return settings.modules.options("llm") if settings is not None else {}


def base_mime(mime: str) -> str:
    """Return a media type without parameters, lower case (``audio/webm;codecs=opus`` -> ``audio/webm``)."""
    return mime.split(";", 1)[0].strip().lower()
