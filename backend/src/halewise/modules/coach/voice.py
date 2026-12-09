# SPDX-License-Identifier: AGPL-3.0-only

"""Voice messages: decode the recording the browser sends (an audio data URL) for the ``transcribe`` port."""

import base64
import binascii
import re
from typing import Final

from halewise.core.errors import ValidationFailedError
from halewise.core.i18n import Text
from halewise.modules.llm.ports import MAX_AUDIO_BYTES

_DATA_URL: Final = re.compile(r"^data:(?P<type>[^,]*?);base64,(?P<data>[A-Za-z0-9+/]*={0,2})$", re.DOTALL)
"""``data:<type>[;<params>];base64,<data>``; the type keeps its parameters (``audio/webm;codecs=opus``)."""

INVALID_MESSAGE: Final = Text(
    "The recording is no valid data URL.", "Die Aufnahme ist keine gültige Data-URL."
)


def decode_audio_data_url(url: str) -> tuple[bytes, str]:
    """Turn an audio data URL into bytes and its media type (with parameters, as the browser recorded it).

    The type itself is checked by :meth:`halewise.modules.llm.ports.LLM.transcribe`.

    Args:
        url: The data URL, e.g. ``data:audio/webm;codecs=opus;base64,GkXf…``.

    Returns:
        The decoded recording and its media type.

    Raises:
        ValidationFailedError: If ``url`` is no base64 data URL or the recording is larger than
            :data:`~halewise.modules.llm.ports.MAX_AUDIO_BYTES`.
    """
    match = _DATA_URL.match(url.strip())
    if match is None:
        raise ValidationFailedError(INVALID_MESSAGE)
    encoded = match["data"]
    # base64 grows by 4/3; reject oversized input before decoding it.
    if len(encoded) // 4 * 3 > MAX_AUDIO_BYTES + 2:
        limit = MAX_AUDIO_BYTES // (1024 * 1024)
        raise ValidationFailedError(
            Text(
                f"The recording is too large (at most {limit} MB).",
                f"Die Aufnahme ist zu groß (höchstens {limit} MB).",
            )
        )
    try:
        audio = base64.b64decode(encoded, validate=True)
    except binascii.Error as exc:
        raise ValidationFailedError(INVALID_MESSAGE) from exc
    return audio, match["type"].strip()
