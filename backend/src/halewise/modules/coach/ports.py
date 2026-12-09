# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``coach`` module: the only file other modules may import.

Ports change additively only (update the tests in the same commit).

The chat itself is streamed over HTTP (``POST /api/coach/sessions/{id}/turns``, see
:mod:`halewise.contracts.stream`); this port offers the stored sessions, the undo of action cards and the weekly
reviews the coach writes by itself (``coach.review_created``). Voice messages are turned into text first
(``POST /api/coach/transcribe``); the user checks the text and sends it as a normal message.
"""

from datetime import date, datetime
from typing import Final, Protocol

from pydantic import Field

from halewise.contracts.base import ContractModel
from halewise.contracts.stream import UIMessage
from halewise.contracts.tools import ToolCall, ToolResult


class CoachSessionIn(ContractModel):
    """A new chat session."""

    title: str | None = Field(default=None, max_length=200)
    """Title; default: the start of the first message."""


class CoachSession(ContractModel):
    """A stored chat session."""

    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class UndoRequest(ContractModel):
    """Revert the change of an action card."""

    call: ToolCall
    """The card's ``undo`` call."""
    message_id: str | None = None
    """Assistant message that holds the card (then the stored card is marked ``undone``)."""
    action_id: str | None = None
    """ID of the ``data-action`` part (the card)."""


class CoachReview(ContractModel):
    """A weekly review the coach wrote into its own chat session."""

    id: str
    week: str
    """ISO calendar week, e.g. ``2026-W46``."""
    week_start: date
    """Monday of the reviewed week."""
    session_id: str | None = None
    """Chat session with the full review (``None`` once the session was deleted)."""
    summary: str
    """Short conclusion ("Fazit", 1-2 sentences)."""
    created_at: datetime
    read_at: datetime | None = None
    """When the session was opened (``None``: still unread)."""


class ReviewSettings(ContractModel):
    """When the coach writes the weekly review (local time of the user)."""

    enabled: bool = True
    weekday: int = Field(default=6, ge=0, le=6)
    """0 = Monday ... 6 = Sunday."""
    time: str = Field(default="19:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    """``HH:MM``."""


MAX_AUDIO_DATA_URL: Final = 36 * 1024 * 1024
"""Longest accepted audio data URL: 25 MB of audio (``llm.ports.MAX_AUDIO_BYTES``) in base64 plus the header."""


class TranscribeRequest(ContractModel):
    """A voice message to turn into text."""

    audio: str = Field(min_length=1, max_length=MAX_AUDIO_DATA_URL)
    """The recording as a data URL, e.g. ``data:audio/webm;codecs=opus;base64,…`` (Chrome, Firefox) or
    ``data:audio/mp4;base64,…`` (Safari); at most 25 MB of audio."""
    language: str = Field(default="de", pattern=r"^[a-z]{2}$")
    """ISO 639-1 code of the spoken language."""


class Transcription(ContractModel):
    """The recognized text of a voice message."""

    text: str
    """Recognized text (empty if nothing was understood); the user edits it before sending."""


class VoiceStatus(ContractModel):
    """Whether voice messages work (speech recognition is set up)."""

    available: bool
    detail: str | None = None
    """German explanation when unavailable."""


class CoachService(Protocol):
    """Chat sessions with the coach."""

    async def create_session(self, data: CoachSessionIn) -> CoachSession:
        """Start a new, empty session."""
        ...

    async def today_session(self) -> CoachSession:
        """Return today's session (the newest one started today in the user's time zone) or start it.

        The chat window always opens today's session, so every day begins a new conversation.
        """
        ...

    async def list_sessions(self, limit: int = 50) -> list[CoachSession]:
        """Return the sessions, most recently used first."""
        ...

    async def get_session(self, session_id: str) -> CoachSession:
        """Return one session.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def delete_session(self, session_id: str) -> None:
        """Delete a session with its messages.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def messages(self, session_id: str) -> list[UIMessage]:
        """Return the messages of a session, oldest first.

        Raises:
            NotFoundError: If the session does not exist.
        """
        ...

    async def undo(self, data: UndoRequest) -> ToolResult:
        """Run the undo call of an action card and mark the stored card ``undone``.

        Raises:
            NotFoundError: If the given message or card does not exist.
            ConflictError: If the card was already undone or its undo call differs.
        """
        ...

    # Weekly reviews --------------------------------------------------------------------------------
    async def latest_review(self) -> CoachReview | None:
        """Return the newest weekly review (``None`` if there is none yet)."""
        ...

    async def create_review(self, day: date | None = None) -> CoachReview:
        """Let the coach write the weekly review now into a new session and publish ``coach.review_created``.

        Args:
            day: Reference day (default: today). Friday to Sunday review their own week, Monday to Thursday the
                previous one.

        Raises:
            ConflictError: If that week already has a review.
            UnavailableError: If no model is usable or ``insights`` is switched off.
            RateLimitedError: If the model's usage limit is reached.
        """
        ...

    async def mark_review_read(self, review_id: str) -> CoachReview:
        """Mark a review as read (its session was opened).

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def review_settings(self) -> ReviewSettings:
        """Return when the weekly review is written."""
        ...

    async def update_review_settings(self, data: ReviewSettings) -> ReviewSettings:
        """Change when the weekly review is written."""
        ...

    # Voice messages --------------------------------------------------------------------------------
    async def voice_status(self) -> VoiceStatus:
        """Return whether voice messages work (the ``llm`` role ``transcribe`` has a usable model)."""
        ...

    async def transcribe(self, data: TranscribeRequest) -> Transcription:
        """Turn a voice message into text (nothing is stored or sent to the coach).

        Raises:
            ValidationFailedError: If the recording is no base64 data URL, empty, too large or of an unsupported
                type.
            UnavailableError: If speech recognition is not set up or fails.
            RateLimitedError: If the speech recognition server reports too many requests.
        """
        ...
