# SPDX-License-Identifier: AGPL-3.0-only

"""Coach chat stream protocol.

The coach streams its answer as Server-Sent Events following the **AI SDK UI message stream** (protocol ``v1``), so
the frontend can render it incrementally. Every SSE event carries one JSON *part* in its ``data:`` line; the stream
ends with ``data: [DONE]``. Comment lines (``: heartbeat``) keep idle connections alive.

Tools run on the server: the model's tool calls are not streamed as ``tool-*`` parts. Every *mutating* tool call
becomes an action card (``data-action``: "Eingetragen: 200 g Skyr" with undo and a link), read-only calls may show a
transient ``data-status``.

This module defines:
    * the stream parts (:data:`StreamPart`) and their SSE encoding (:func:`encode_part`, :func:`encode_done`),
    * the persisted message form (:class:`UIMessage`) returned when a session is loaded,
    * the request body of a turn (:class:`TurnRequest`),
    * a small decoder used by tests (:func:`decode_stream`).
"""

from collections.abc import AsyncIterable, AsyncIterator, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Final, Literal

from pydantic import AwareDatetime, Field, TypeAdapter

from halewise.contracts.base import ContractModel
from halewise.contracts.tools import ToolCall

# --------------------------------------------------------------------------------------------------
# Transport constants
# --------------------------------------------------------------------------------------------------
SSE_MEDIA_TYPE: Final = "text/event-stream"
"""Media type of the stream response."""

UI_MESSAGE_STREAM_HEADERS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "Content-Type": SSE_MEDIA_TYPE,
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "x-vercel-ai-ui-message-stream": "v1",
    }
)
"""Headers every stream response must carry."""

HEARTBEAT_INTERVAL_S: Final = 15.0
"""Send :data:`HEARTBEAT` when nothing else was sent for this many seconds."""

HEARTBEAT: Final = b": heartbeat\n\n"
"""SSE comment that keeps idle connections (and proxies) alive; ignored by clients."""

DONE_MARKER: Final = "[DONE]"
"""Payload of the final SSE event."""


class StatusPhase(StrEnum):
    """What the coach is doing right now (``data-status``); the frontend maps phases to i18n texts."""

    THINKING = "thinking"
    TOOL = "tool"
    """Running a tool (``label`` names it, e.g. "Suche Lebensmittel …")."""


class NoticeKind(StrEnum):
    """Severity of a ``data-notice``."""

    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"


# --------------------------------------------------------------------------------------------------
# Stream parts
# --------------------------------------------------------------------------------------------------
class StartPart(ContractModel):
    """Begins an assistant message."""

    type: Literal["start"] = "start"
    message_id: str
    """ID of the assistant message being streamed."""


class StartStepPart(ContractModel):
    """Begins a step (one model call and the tools it called)."""

    type: Literal["start-step"] = "start-step"


class FinishStepPart(ContractModel):
    """Ends the current step."""

    type: Literal["finish-step"] = "finish-step"


class TextStartPart(ContractModel):
    """Begins a text block."""

    type: Literal["text-start"] = "text-start"
    id: str
    """ID of the text block; deltas and end refer to it."""


class TextDeltaPart(ContractModel):
    """Appends text (Markdown) to a text block."""

    type: Literal["text-delta"] = "text-delta"
    id: str
    delta: str


class TextEndPart(ContractModel):
    """Ends a text block."""

    type: Literal["text-end"] = "text-end"
    id: str


class ActionCard(ContractModel):
    """A change the coach made through a tool, shown as a card with undo and a link."""

    tool: str
    """Tool that made the change, e.g. ``nutrition_add_entry``."""
    summary: str
    """Short German sentence, e.g. "Eingetragen: 200 g Skyr – 130 kcal"."""
    link: str | None = None
    """Frontend route that shows the affected item."""
    undo: ToolCall | None = None
    """Tool call that reverts the change (``None``: not revertible)."""
    undone: bool = False
    """Whether the user already reverted it (the same ``id`` is sent again with ``undone: true``)."""


class DataActionPart(ContractModel):
    """Adds an action card; the same ``id`` again replaces (updates) it."""

    type: Literal["data-action"] = "data-action"
    id: str
    data: ActionCard


class StatusData(ContractModel):
    """Payload of ``data-status``."""

    phase: StatusPhase
    label: str
    """Short German text, e.g. "Suche Lebensmittel …"."""


class DataStatusPart(ContractModel):
    """Transient progress indicator (not stored in the message)."""

    type: Literal["data-status"] = "data-status"
    transient: Literal[True] = True
    data: StatusData


class NoticeData(ContractModel):
    """Payload of ``data-notice``."""

    kind: NoticeKind
    text: str
    """Short German text."""
    href: str | None = None
    """Optional in-app link, e.g. ``/settings``."""
    retry_after_s: float | None = None
    """For rate limits: seconds until the coach is available again ("Trainer pausiert bis 15:00")."""


class DataNoticePart(ContractModel):
    """Transient notice such as "Trainer pausiert bis 15:00" (not stored in the message)."""

    type: Literal["data-notice"] = "data-notice"
    transient: Literal[True] = True
    data: NoticeData


class ErrorPart(ContractModel):
    """The run failed; the text is shown to the user."""

    type: Literal["error"] = "error"
    error_text: str


class AbortPart(ContractModel):
    """The run was cancelled."""

    type: Literal["abort"] = "abort"


class FinishPart(ContractModel):
    """Ends the assistant message."""

    type: Literal["finish"] = "finish"


type StreamPart = Annotated[
    StartPart
    | StartStepPart
    | FinishStepPart
    | TextStartPart
    | TextDeltaPart
    | TextEndPart
    | DataActionPart
    | DataStatusPart
    | DataNoticePart
    | ErrorPart
    | AbortPart
    | FinishPart,
    Field(discriminator="type"),
]
"""Any stream part, discriminated by ``type``."""

STREAM_PART_ADAPTER: Final[TypeAdapter[StreamPart]] = TypeAdapter(StreamPart)
"""Validates and serializes stream parts."""


# --------------------------------------------------------------------------------------------------
# Persisted messages (AI SDK UIMessage)
# --------------------------------------------------------------------------------------------------
class TextMessagePart(ContractModel):
    """Text of a message (deltas joined)."""

    type: Literal["text"] = "text"
    text: str


class StepStartMessagePart(ContractModel):
    """Boundary between steps."""

    type: Literal["step-start"] = "step-start"


class DataActionMessagePart(ContractModel):
    """Action card in its latest state."""

    type: Literal["data-action"] = "data-action"
    id: str
    data: ActionCard


type MessagePart = Annotated[
    TextMessagePart | StepStartMessagePart | DataActionMessagePart,
    Field(discriminator="type"),
]
"""Any part of a persisted message."""


class MessageMetadata(ContractModel):
    """Server-side metadata of a message."""

    created_at: AwareDatetime
    model: str | None = None
    """Model that produced an assistant message (e.g. ``openai_compatible:qwen3:14b``)."""


class UIMessage(ContractModel):
    """A chat message in AI SDK ``UIMessage`` shape (server holds the history)."""

    id: str
    role: Literal["user", "assistant"]
    parts: list[MessagePart]
    metadata: MessageMetadata | None = None


# --------------------------------------------------------------------------------------------------
# Turn request
# --------------------------------------------------------------------------------------------------
MAX_IMAGE_DATA_URL_CHARS: Final = 7_000_000
"""Longest image data URL of a turn (about 5 MB of image, a common limit of the model APIs)."""


class TurnRequest(ContractModel):
    """Body of a new turn: only the user's new message, never the history (the server holds it)."""

    client_message_id: str
    """Client-generated ID of the user message (idempotency)."""
    text: str = Field(min_length=1, max_length=8000)
    image: str | None = Field(
        default=None,
        max_length=MAX_IMAGE_DATA_URL_CHARS,
        pattern=r"^data:image/(jpeg|png|webp|gif);base64,[A-Za-z0-9+/]+={0,2}$",
    )
    """Optional photo as a data URL (e.g. of a product); it goes to the model with this turn only, the stored
    message just notes it."""


# --------------------------------------------------------------------------------------------------
# SSE encoding
# --------------------------------------------------------------------------------------------------
def encode_part(part: StreamPart) -> bytes:
    """Encode one stream part as an SSE event.

    The JSON is compact, uses camelCase keys and omits ``None`` fields. JSON never contains raw newlines, so
    every event is exactly one ``data:`` line followed by a blank line.

    Args:
        part: The part to send.

    Returns:
        UTF-8 bytes of ``data: <json>`` followed by a blank line.
    """
    payload = part.model_dump_json(by_alias=True, exclude_none=True)
    return b"data: " + payload.encode("utf-8") + b"\n\n"


def encode_done() -> bytes:
    """Return the terminating SSE event ``data: [DONE]``."""
    return f"data: {DONE_MARKER}\n\n".encode()


def encode_heartbeat() -> bytes:
    """Return the heartbeat comment (see :data:`HEARTBEAT`)."""
    return HEARTBEAT


async def encode_stream(parts: AsyncIterable[StreamPart]) -> AsyncIterator[bytes]:
    """Encode parts as SSE events and terminate the stream with ``data: [DONE]``.

    Args:
        parts: Parts in order (live or replayed).

    Yields:
        Encoded events; heartbeats are added by the HTTP layer.
    """
    async for part in parts:
        yield encode_part(part)
    yield encode_done()


@dataclass(frozen=True, slots=True)
class SseEvent:
    """One decoded SSE event: either a comment or a data payload."""

    data: str | None = None
    """Joined ``data:`` lines, or ``None`` for a pure comment."""
    comment: str | None = None
    """Comment text (without the leading colon), if the event was a comment."""


def iter_sse_events(raw: str | bytes) -> Iterator[SseEvent]:
    """Split an SSE byte stream into events (minimal parser for ``data:`` and comment lines).

    Args:
        raw: Complete stream content.

    Yields:
        Events in order. ``event:``/``id:``/``retry:`` fields are ignored (Halewise does not send them).
    """
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for block in text.split("\n\n"):
        if not block:
            continue
        data_lines: list[str] = []
        comments: list[str] = []
        for line in block.split("\n"):
            if line.startswith(":"):
                comments.append(line[1:].strip())
            elif line.startswith("data:"):
                value = line[5:]
                data_lines.append(value[1:] if value.startswith(" ") else value)
        if data_lines:
            yield SseEvent(data="\n".join(data_lines))
        elif comments:
            yield SseEvent(comment="\n".join(comments))


@dataclass(frozen=True, slots=True)
class DecodedStream:
    """Result of :func:`decode_stream`."""

    parts: list[StreamPart]
    """Parts in order."""
    done: bool
    """Whether the stream ended with ``[DONE]``."""
    heartbeats: int
    """Number of comment events."""


def decode_stream(raw: str | bytes) -> DecodedStream:
    """Decode a complete UI message stream into typed parts.

    Args:
        raw: Complete stream content as produced by :func:`encode_part` and friends.

    Returns:
        The decoded parts and stream metadata.

    Raises:
        ValueError: If data follows the ``[DONE]`` marker.
        pydantic.ValidationError: If a payload is not a valid part.
    """
    parts: list[StreamPart] = []
    done = False
    heartbeats = 0
    for event in iter_sse_events(raw):
        if event.data is None:
            heartbeats += 1
            continue
        if done:
            raise ValueError("data after [DONE]")
        if event.data == DONE_MARKER:
            done = True
            continue
        parts.append(STREAM_PART_ADAPTER.validate_json(event.data))
    return DecodedStream(parts=parts, done=done, heartbeats=heartbeats)
