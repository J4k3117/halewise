# SPDX-License-Identifier: AGPL-3.0-only

"""One chat turn: store the user's message, let the model answer with tools, stream the UI message parts.

The turn outlives the HTTP request's unit of work, so it opens its own scopes: one to prepare (store the user
message, resolve the model), one per tool the adapter runs, one to store the answer.

Stream (see :mod:`halewise.contracts.stream`): ``start``, ``start-step``, a transient ``data-status`` while
thinking, text blocks, a ``data-action`` card for every *mutating* tool (summary, link, undo), a transient
``data-status`` for read-only tools, ``data-notice`` when the model's usage limit is reached, ``error`` on failures,
``finish-step``, ``finish``.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Final

import anyio
import structlog

from halewise.contracts.stream import (
    ActionCard,
    DataActionMessagePart,
    DataActionPart,
    DataNoticePart,
    DataStatusPart,
    ErrorPart,
    FinishPart,
    FinishStepPart,
    MessageMetadata,
    MessagePart,
    NoticeData,
    NoticeKind,
    StartPart,
    StartStepPart,
    StatusData,
    StatusPhase,
    StepStartMessagePart,
    StreamPart,
    TextDeltaPart,
    TextEndPart,
    TextMessagePart,
    TextStartPart,
    TurnRequest,
    UIMessage,
)
from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import ConflictError, HalewiseError, NotFoundError
from halewise.core.i18n import DEFAULT_LANGUAGE, Language, Text, tr
from halewise.core.ids import new_id
from halewise.core.runtime import Runtime
from halewise.modules.coach.prompt import system_prompt, user_context
from halewise.modules.coach.service import CoachServiceImpl
from halewise.modules.llm.ports import (
    LLM,
    ChatMessage,
    ChatModel,
    Finished,
    LLMUnavailable,
    RateLimited,
    TextDelta,
    ToolDef,
    ToolExecuted,
    ToolSession,
)

log = structlog.get_logger(__name__)

THINKING_LABEL: Final = Text("Thinking …", "Denke nach …")
GENERIC_ERROR: Final = Text(
    "Something went wrong. The details are in the server log.",
    "Etwas ist schiefgelaufen. Die Einzelheiten stehen im Server-Log.",
)


@dataclass(slots=True)
class _Answer:
    """The assistant message as it is being streamed."""

    parts: list[MessagePart] = field(default_factory=lambda: [StepStartMessagePart()])
    text_id: str | None = None
    text: list[str] = field(default_factory=list)
    actions: int = 0
    texts: int = 0
    model: str | None = None

    def start_text(self) -> str:
        self.texts += 1
        self.text_id = f"text-{self.texts}"
        self.text = []
        return self.text_id

    def end_text(self) -> str | None:
        text_id, self.text_id = self.text_id, None
        if text_id is not None and "".join(self.text).strip():
            self.parts.append(TextMessagePart(text="".join(self.text)))
        return text_id

    @property
    def has_content(self) -> bool:
        return len(self.parts) > 1


def rate_limit_text(
    runtime: Runtime, retry_after_s: float | None, language: Language = DEFAULT_LANGUAGE
) -> str:
    """Notice for a reached usage limit ("The trainer pauses until 15:00 …")."""
    if retry_after_s:
        until = (runtime.clock.now() + timedelta(seconds=retry_after_s)).astimezone(runtime.settings.zone)
        return tr(
            language,
            f"The trainer pauses until {until:%H:%M} – the language model's usage limit is reached.",
            f"Der Trainer pausiert bis {until:%H:%M} – das Nutzungslimit des Sprachmodells ist erreicht.",
        )
    return tr(
        language,
        "The trainer pauses – the language model's usage limit is reached. Please try again later.",
        "Der Trainer pausiert – das Nutzungslimit des Sprachmodells ist erreicht. Versuch es später noch einmal.",
    )


@dataclass(slots=True, kw_only=True)
class Turn:
    """A prepared turn; :meth:`parts` runs it."""

    runtime: Runtime
    session_id: str
    assistant_id: str
    system: str
    history: list[ChatMessage]
    tools: list[ToolDef]
    model: ChatModel | None
    unavailable: str | None
    language: Language = DEFAULT_LANGUAGE

    async def execute(self, call: ToolCall) -> ToolResult:
        """Run a tool the model asked for, in its own unit of work."""
        async with self.runtime.scope() as scope:
            return await self.runtime.tools.call(scope, call)

    def _mutates(self, call: ToolCall, result: ToolResult) -> bool:
        try:
            return self.runtime.tools.get(call.name).mutates
        except NotFoundError:
            return result.undo is not None

    async def parts(self) -> AsyncIterator[StreamPart]:
        """Run the model and yield the stream parts; the answer is stored even if the client disconnects."""
        answer = _Answer()
        yield StartPart(message_id=self.assistant_id)
        yield StartStepPart()
        try:
            if self.model is None:
                yield ErrorPart(error_text=self.unavailable or GENERIC_ERROR.get(self.language))
            else:
                yield DataStatusPart(
                    data=StatusData(phase=StatusPhase.THINKING, label=THINKING_LABEL.get(self.language))
                )
                session = ToolSession(execute=self.execute)
                async for event in self.model.chat(self.system, self.history, self.tools, session):
                    for part in self._translate(event, answer):
                        yield part
                text_id = answer.end_text()
                if text_id is not None:
                    yield TextEndPart(id=text_id)
        except RateLimited as exc:
            yield DataNoticePart(
                data=NoticeData(
                    kind=NoticeKind.WARNING,
                    text=rate_limit_text(self.runtime, exc.retry_after_s, self.language),
                    retry_after_s=exc.retry_after_s,
                )
            )
        except HalewiseError as exc:
            log.warning("coach_turn_failed", error=exc.detail or str(exc), code=exc.error_code)
            yield ErrorPart(error_text=exc.detail_in(self.language) or str(exc))
        except Exception:
            log.exception("coach_turn_crashed", session_id=self.session_id)
            yield ErrorPart(error_text=GENERIC_ERROR.get(self.language))
        finally:
            with anyio.CancelScope(shield=True):
                await self._finish(answer)
        yield FinishStepPart()
        yield FinishPart()

    def _translate(self, event: object, answer: _Answer) -> list[StreamPart]:
        parts: list[StreamPart] = []
        if isinstance(event, TextDelta):
            if not event.text:
                return parts
            text_id = answer.text_id
            if text_id is None:
                text_id = answer.start_text()
                parts.append(TextStartPart(id=text_id))
            answer.text.append(event.text)
            parts.append(TextDeltaPart(id=text_id, delta=event.text))
        elif isinstance(event, ToolExecuted):
            text_id = answer.end_text()
            if text_id is not None:
                parts.append(TextEndPart(id=text_id))
            if self._mutates(event.call, event.result):
                answer.actions += 1
                card_id = f"action-{answer.actions}"
                card = ActionCard(
                    tool=event.call.name,
                    summary=event.result.summary,
                    link=event.result.link,
                    undo=event.result.undo,
                )
                answer.parts.append(DataActionMessagePart(id=card_id, data=card))
                parts.append(DataActionPart(id=card_id, data=card))
            else:
                parts.append(
                    DataStatusPart(data=StatusData(phase=StatusPhase.TOOL, label=event.result.summary))
                )
        elif isinstance(event, Finished):
            answer.model = event.model
        return parts

    async def _finish(self, answer: _Answer) -> None:
        """Store the answer (if it has content)."""
        answer.end_text()
        try:
            if answer.has_content:
                async with self.runtime.scope() as scope:
                    message = UIMessage(
                        id=self.assistant_id,
                        role="assistant",
                        parts=answer.parts,
                        metadata=MessageMetadata(created_at=scope.clock.now(), model=answer.model),
                    )
                    await CoachServiceImpl(scope).append(self.session_id, message)
        except Exception:
            log.exception("coach_answer_not_stored", session_id=self.session_id)


PHOTO_NOTE: Final = Text("(photo attached)", "(Foto angehängt)")
"""Stored instead of the photo of a turn (the photo itself only goes to the model once)."""


def stored_text(request: TurnRequest, language: Language = DEFAULT_LANGUAGE) -> str:
    """The text stored for the user's message: with a photo, followed by :data:`PHOTO_NOTE`."""
    return request.text if request.image is None else f"{request.text}\n\n{PHOTO_NOTE.get(language)}"


async def prepare_turn(runtime: Runtime, session_id: str, request: TurnRequest) -> Turn:
    """Store the user's message and resolve the model (before the stream starts, so errors are plain HTTP).

    Raises:
        NotFoundError: If the session does not exist.
        ConflictError: If the message was already sent (same ``clientMessageId``).
    """
    async with runtime.scope() as scope:
        service = CoachServiceImpl(scope)
        await service.session_row(session_id)
        if await service.has_message(session_id, request.client_message_id):
            raise ConflictError(
                Text("This message was already sent.", "Diese Nachricht wurde schon gesendet.")
            )
        now = scope.clock.now()
        language = await scope.language()
        await service.append(
            session_id,
            UIMessage(
                id=request.client_message_id,
                role="user",
                parts=[TextMessagePart(text=stored_text(request, language))],
                metadata=MessageMetadata(created_at=now),
            ),
        )
        history = await service.history(session_id)
        if request.image is not None and history and history[-1].role == "user":
            history[-1] = history[-1].model_copy(update={"images": [request.image]})
        system = system_prompt(
            now.astimezone(scope.zone), scope.settings.timezone, await user_context(scope), language
        )
        model: ChatModel | None = None
        unavailable: str | None = None
        try:
            model = await scope.service(LLM).model("coach")
        except LLMUnavailable as exc:
            unavailable = exc.detail_in(language)
    return Turn(
        runtime=runtime,
        session_id=session_id,
        assistant_id=new_id(),
        system=system,
        history=history,
        tools=[ToolDef.from_spec(spec) for spec in runtime.tools.specs()],
        model=model,
        unavailable=unavailable,
        language=language,
    )
