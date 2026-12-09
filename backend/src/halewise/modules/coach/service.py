# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.coach.ports.CoachService`: sessions, messages, undo, reviews, voice."""

from collections.abc import Sequence
from datetime import date, time, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from halewise.contracts.events import CoachReviewCreated
from halewise.contracts.stream import (
    DataActionMessagePart,
    MessageMetadata,
    MessagePart,
    StepStartMessagePart,
    TextMessagePart,
    UIMessage,
)
from halewise.contracts.tools import ToolResult
from halewise.core.clock import day_start
from halewise.core.errors import ConflictError, NotFoundError, UnavailableError
from halewise.core.i18n import Text
from halewise.core.ids import new_id
from halewise.core.runtime import Scope
from halewise.modules.coach.models import (
    CoachMessageRow,
    CoachReviewRow,
    CoachReviewSettingsRow,
    CoachSessionRow,
)
from halewise.modules.coach.ports import (
    CoachReview,
    CoachSession,
    CoachSessionIn,
    ReviewSettings,
    TranscribeRequest,
    Transcription,
    UndoRequest,
    VoiceStatus,
)
from halewise.modules.coach.prompt import system_prompt, user_context
from halewise.modules.coach.reviews import (
    NUMBERS_HEADING,
    TITLE,
    ReviewDraft,
    due_week,
    iso_week,
    render_review,
    review_task,
    reviewed_week,
    summary_of,
)
from halewise.modules.coach.voice import decode_audio_data_url
from halewise.modules.insights.ports import InsightService
from halewise.modules.llm.ports import LLM, ChatMessage

TITLE_LENGTH = 60
"""Characters of the first message used as the default title."""

HISTORY_LIMIT = 40
"""Messages of the history sent to the model."""


def _to_dto(row: CoachSessionRow) -> CoachSession:
    return CoachSession(id=row.id, title=row.title, created_at=row.created_at, updated_at=row.updated_at)


def _review_dto(row: CoachReviewRow) -> CoachReview:
    return CoachReview(
        id=row.id,
        week=row.week,
        week_start=row.week_start,
        session_id=row.session_id,
        summary=row.summary,
        created_at=row.created_at,
        read_at=row.read_at,
    )


def title_from(text: str) -> str:
    """Return a session title from the first message (one line, at most :data:`TITLE_LENGTH` characters)."""
    line = " ".join(text.split())
    return line if len(line) <= TITLE_LENGTH else line[: TITLE_LENGTH - 1].rstrip() + "…"


def dump_message(message: UIMessage) -> dict[str, object]:
    """Serialize a message for the ``message`` column."""
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)


def to_chat_message(message: UIMessage) -> ChatMessage | None:
    """Turn a stored message into model history (action cards become short notes; ``None`` if empty)."""
    lines: list[str] = []
    for part in message.parts:
        if isinstance(part, TextMessagePart) and part.text.strip():
            lines.append(part.text.strip())
        elif isinstance(part, DataActionMessagePart):
            note = f"[Action {part.data.tool}: {part.data.summary}"
            note += " – undone by the user]" if part.data.undone else "]"
            lines.append(note)
    if not lines:
        return None
    return ChatMessage(role=message.role, content="\n\n".join(lines))


def _review_exists(week: object) -> Text:
    return Text(f"Week {week} already has a review.", f"Für KW {week} gibt es schon einen Rückblick.")


def find_action(parts: Sequence[MessagePart], action_id: str) -> DataActionMessagePart | None:
    """Return the action card ``action_id`` of a message."""
    return next(
        (part for part in parts if isinstance(part, DataActionMessagePart) and part.id == action_id), None
    )


class CoachServiceImpl:
    """Sessions and messages in ``coach_sessions``/``coach_messages``."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    # Sessions --------------------------------------------------------------------------------------
    async def create_session(self, data: CoachSessionIn) -> CoachSession:
        """Start a new, empty session."""
        now = self._scope.clock.now()
        row = CoachSessionRow(title=(data.title or "").strip(), created_at=now, updated_at=now)
        self._scope.session.add(row)
        await self._scope.session.flush()
        return _to_dto(row)

    async def today_session(self) -> CoachSession:
        """Return today's session (started today in the user's time zone) or start it."""
        today = self._scope.today()
        since = day_start(today, self._scope.zone)
        until = day_start(today + timedelta(days=1), self._scope.zone)
        row = await self._scope.session.scalar(
            select(CoachSessionRow)
            .where(CoachSessionRow.created_at >= since, CoachSessionRow.created_at < until)
            .order_by(CoachSessionRow.created_at.desc())
            .limit(1)
        )
        if row is not None:
            return _to_dto(row)
        return await self.create_session(CoachSessionIn())

    async def list_sessions(self, limit: int = 50) -> list[CoachSession]:
        """Return the sessions, most recently used first."""
        query = select(CoachSessionRow).order_by(CoachSessionRow.updated_at.desc()).limit(limit)
        return [_to_dto(row) for row in (await self._scope.session.scalars(query)).all()]

    async def get_session(self, session_id: str) -> CoachSession:
        """Return one session."""
        return _to_dto(await self.session_row(session_id))

    async def delete_session(self, session_id: str) -> None:
        """Delete a session with its messages."""
        row = await self.session_row(session_id)
        await self._scope.session.execute(delete(CoachMessageRow).where(CoachMessageRow.session_id == row.id))
        await self._scope.session.delete(row)
        await self._scope.session.flush()

    async def session_row(self, session_id: str) -> CoachSessionRow:
        """Return the row of a session.

        Raises:
            NotFoundError: If it does not exist.
        """
        row = await self._scope.session.get(CoachSessionRow, session_id)
        if row is None:
            raise NotFoundError(Text("This conversation does not exist.", "Dieses Gespräch gibt es nicht."))
        return row

    # Messages --------------------------------------------------------------------------------------
    async def messages(self, session_id: str) -> list[UIMessage]:
        """Return the messages of a session, oldest first."""
        await self.session_row(session_id)
        return [UIMessage.model_validate(row.message) for row in await self._message_rows(session_id)]

    async def history(self, session_id: str) -> list[ChatMessage]:
        """Return the latest messages as model history."""
        messages = await self.messages(session_id)
        converted = [chat for message in messages if (chat := to_chat_message(message)) is not None]
        return converted[-HISTORY_LIMIT:]

    async def has_message(self, session_id: str, message_id: str) -> bool:
        """Return whether the session already holds a message with this ID."""
        found = await self._scope.session.scalar(
            select(CoachMessageRow.id).where(
                CoachMessageRow.session_id == session_id, CoachMessageRow.message_id == message_id
            )
        )
        return found is not None

    async def append(self, session_id: str, message: UIMessage) -> None:
        """Store a message at the end of a session (sets the title from the first user message)."""
        session = await self.session_row(session_id)
        position = await self._scope.session.scalar(
            select(func.coalesce(func.max(CoachMessageRow.position), -1)).where(
                CoachMessageRow.session_id == session_id
            )
        )
        self._scope.session.add(
            CoachMessageRow(
                session_id=session_id,
                position=int(position if position is not None else -1) + 1,
                message_id=message.id,
                role=message.role,
                message=dump_message(message),
            )
        )
        if not session.title and message.role == "user":
            text = " ".join(part.text for part in message.parts if isinstance(part, TextMessagePart))
            session.title = title_from(text)
        session.updated_at = self._scope.clock.now()
        await self._scope.session.flush()

    async def _message_rows(self, session_id: str) -> list[CoachMessageRow]:
        query = (
            select(CoachMessageRow)
            .where(CoachMessageRow.session_id == session_id)
            .order_by(CoachMessageRow.position)
        )
        return list((await self._scope.session.scalars(query)).all())

    # Undo ------------------------------------------------------------------------------------------
    async def undo(self, data: UndoRequest) -> ToolResult:
        """Run the undo call of an action card and mark the stored card ``undone``."""
        if data.message_id is None or data.action_id is None:
            return await self._scope.runtime.tools.call(self._scope, data.call)
        row = await self._scope.session.scalar(
            select(CoachMessageRow).where(
                CoachMessageRow.message_id == data.message_id, CoachMessageRow.role == "assistant"
            )
        )
        if row is None:
            raise NotFoundError(Text("This message does not exist.", "Diese Nachricht gibt es nicht."))
        message = UIMessage.model_validate(row.message)
        card = find_action(message.parts, data.action_id)
        if card is None:
            raise NotFoundError(Text("This action does not exist.", "Diese Aktion gibt es nicht."))
        if card.data.undone:
            raise ConflictError(
                Text("This action was already undone.", "Diese Aktion wurde schon rückgängig gemacht.")
            )
        if card.data.undo != data.call:
            raise ConflictError(
                Text(
                    "The undo call does not match this action.",
                    "Der Rückgängig-Aufruf passt nicht zu dieser Aktion.",
                )
            )
        result = await self._scope.runtime.tools.call(self._scope, data.call)
        card.data.undone = True
        row.message = dump_message(message)
        await self._scope.session.flush()
        return result

    # Weekly reviews --------------------------------------------------------------------------------
    async def latest_review(self) -> CoachReview | None:
        """Return the newest weekly review (``None`` if there is none yet)."""
        row = await self._scope.session.scalar(
            select(CoachReviewRow).order_by(CoachReviewRow.week_start.desc()).limit(1)
        )
        return _review_dto(row) if row is not None else None

    async def has_review(self, week_start: date) -> bool:
        """Return whether the week starting on ``week_start`` already has a review."""
        found = await self._scope.session.scalar(
            select(CoachReviewRow.id).where(CoachReviewRow.week == iso_week(week_start))
        )
        return found is not None

    async def create_review(self, day: date | None = None) -> CoachReview:
        """Let the coach write the weekly review now (see :func:`~halewise.modules.coach.reviews.reviewed_week`)."""
        return await self.write_review(reviewed_week(day or self._scope.today()))

    async def write_review(self, week_start: date) -> CoachReview:
        """Write the review of the week starting on ``week_start`` into a new session and publish the event.

        The model is asked before anything is written, so a failing model leaves no empty session behind.

        Raises:
            ConflictError: If that week already has a review.
            UnavailableError: If no model is usable or ``insights`` is switched off.
            RateLimitedError: If the model's usage limit is reached.
        """
        week = iso_week(week_start)
        if await self.has_review(week_start):
            raise ConflictError(_review_exists(week_start.isocalendar().week))
        if not self._scope.has_service(InsightService):
            raise UnavailableError(
                Text(
                    'The weekly review needs the module "insights".',
                    "Für den Wochenrückblick fehlt das Modul „insights“.",
                )
            )
        language = await self._scope.language()
        numbers = await self._scope.service(InsightService).week_review(week_start)
        now = self._scope.clock.now()
        system = system_prompt(
            now.astimezone(self._scope.zone),
            self._scope.settings.timezone,
            await user_context(self._scope),
            language,
        )
        data = numbers.model_dump_json(exclude_none=True)
        answer = await self._scope.service(LLM).complete_json(
            system + review_task(numbers, language),
            [ChatMessage(role="user", content=f"{NUMBERS_HEADING.get(language)}\n{data}")],
            ReviewDraft.model_json_schema(),
        )
        draft = ReviewDraft.model_validate(answer)

        session = await self.create_session(
            CoachSessionIn(title=TITLE.get(language).format(week=numbers.iso_week))
        )
        await self.append(
            session.id,
            UIMessage(
                id=new_id(),
                role="assistant",
                parts=[StepStartMessagePart(), TextMessagePart(text=render_review(draft, numbers, language))],
                metadata=MessageMetadata(created_at=now),
            ),
        )
        row = CoachReviewRow(
            week=week,
            week_start=week_start,
            session_id=session.id,
            summary=summary_of(draft, numbers, language),
            created_at=now,
        )
        self._scope.session.add(row)
        try:
            await self._scope.session.flush()  # a parallel writer of the same week loses here (unique week)
        except IntegrityError as exc:
            raise ConflictError(_review_exists(numbers.iso_week)) from exc
        await self._scope.bus.publish(CoachReviewCreated(session_id=session.id, week=week))
        return _review_dto(row)

    async def run_due_review(self) -> CoachReview | None:
        """Write the review that is due now (also a missed one after a restart); ``None`` if nothing is due."""
        settings = await self.review_settings()
        if not settings.enabled:
            return None
        hour, minute = (int(part) for part in settings.time.split(":"))
        now = self._scope.clock.now().astimezone(self._scope.zone)
        week_start = due_week(now, settings.weekday, time(hour, minute))
        if await self.has_review(week_start):
            return None
        return await self.write_review(week_start)

    async def mark_review_read(self, review_id: str) -> CoachReview:
        """Mark a review as read (its session was opened)."""
        row = await self._scope.session.get(CoachReviewRow, review_id)
        if row is None:
            raise NotFoundError(
                Text("This weekly review does not exist.", "Diesen Wochenrückblick gibt es nicht.")
            )
        if row.read_at is None:
            row.read_at = self._scope.clock.now()
            await self._scope.session.flush()
        return _review_dto(row)

    async def review_settings(self) -> ReviewSettings:
        """Return when the weekly review is written (defaults without a stored row)."""
        row = await self._scope.session.get(CoachReviewSettingsRow, 1)
        if row is None:
            return ReviewSettings()
        return ReviewSettings(enabled=row.enabled, weekday=row.weekday, time=f"{row.at:%H:%M}")

    async def update_review_settings(self, data: ReviewSettings) -> ReviewSettings:
        """Change when the weekly review is written."""
        hour, minute = (int(part) for part in data.time.split(":"))
        row = await self._scope.session.get(CoachReviewSettingsRow, 1)
        if row is None:
            row = CoachReviewSettingsRow(id=1)
            self._scope.session.add(row)
        row.enabled = data.enabled
        row.weekday = data.weekday
        row.at = time(hour, minute)
        row.updated_at = self._scope.clock.now()
        await self._scope.session.flush()
        return await self.review_settings()

    # Voice messages --------------------------------------------------------------------------------
    async def voice_status(self) -> VoiceStatus:
        """Return whether the ``llm`` role ``transcribe`` has a usable model."""
        status = await self._scope.service(LLM).status("transcribe")
        return VoiceStatus(available=status.available, detail=status.detail)

    async def transcribe(self, data: TranscribeRequest) -> Transcription:
        """Decode the recording and turn it into text with the ``transcribe`` port."""
        audio, mime = decode_audio_data_url(data.audio)
        text = await self._scope.service(LLM).transcribe(audio, mime, language=data.language)
        return Transcription(text=text)
