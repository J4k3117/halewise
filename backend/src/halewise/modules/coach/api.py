# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``coach`` module (mounted at ``/api``): sessions, messages, turns (SSE), undo, reviews, voice."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from halewise.contracts.stream import StreamPart, TurnRequest, UIMessage, encode_stream
from halewise.contracts.tools import ToolResult
from halewise.core.http import (
    PROBLEM_RESPONSES,
    RuntimeDep,
    ScopeDep,
    UIMessageStreamResponse,
    operation_id,
    sse_responses,
)
from halewise.modules.coach.ports import (
    CoachReview,
    CoachService,
    CoachSession,
    CoachSessionIn,
    ReviewSettings,
    TranscribeRequest,
    Transcription,
    UndoRequest,
    VoiceStatus,
)
from halewise.modules.coach.turn import prepare_turn

router = APIRouter(
    prefix="/coach", tags=["coach"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES
)


def get_service(scope: ScopeDep) -> CoachService:
    """Return the coach service of the request's scope."""
    return scope.service(CoachService)


ServiceDep = Annotated[CoachService, Depends(get_service)]


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_session(service: ServiceDep, data: CoachSessionIn) -> CoachSession:
    """Start a new chat session."""
    return await service.create_session(data)


@router.post("/sessions/today")
async def today_session(service: ServiceDep) -> CoachSession:
    """Return today's chat session or start it (one conversation per day)."""
    return await service.today_session()


@router.get("/sessions")
async def list_sessions(
    service: ServiceDep, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[CoachSession]:
    """List the chat sessions, most recently used first."""
    return await service.list_sessions(limit)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(service: ServiceDep, session_id: str) -> None:
    """Delete a chat session with its messages."""
    await service.delete_session(session_id)


@router.get("/sessions/{session_id}/messages")
async def list_messages(service: ServiceDep, session_id: str) -> list[UIMessage]:
    """The messages of a session (AI SDK ``UIMessage`` shape), oldest first."""
    return await service.messages(session_id)


@router.post(
    "/sessions/{session_id}/turns",
    response_class=UIMessageStreamResponse,
    responses=sse_responses(
        "StreamPart", StreamPart, description="The coach's answer as a UI message stream"
    ),
)
async def run_turn(runtime: RuntimeDep, session_id: str, data: TurnRequest) -> UIMessageStreamResponse:
    """Send a message to the coach and stream the answer (text, action cards, notices)."""
    turn = await prepare_turn(runtime, session_id, data)
    return UIMessageStreamResponse(encode_stream(turn.parts()))


@router.post("/actions/undo")
async def undo_action(service: ServiceDep, data: UndoRequest) -> ToolResult:
    """Revert the change of an action card (runs its ``undo`` call and marks the card ``undone``)."""
    return await service.undo(data)


@router.get("/reviews/latest")
async def latest_review(service: ServiceDep) -> CoachReview | None:
    """The newest weekly review: short conclusion ("Fazit") and its session (``null`` if there is none yet)."""
    return await service.latest_review()


@router.post("/reviews", status_code=status.HTTP_201_CREATED)
async def create_review(service: ServiceDep) -> CoachReview:
    """Let the coach write the weekly review now (Friday to Sunday: this week, else the previous one)."""
    return await service.create_review()


@router.post("/reviews/{review_id}/read")
async def mark_review_read(service: ServiceDep, review_id: str) -> CoachReview:
    """Mark a weekly review as read (its session was opened; the dot at the coach button goes away)."""
    return await service.mark_review_read(review_id)


@router.get("/review-settings")
async def review_settings(service: ServiceDep) -> ReviewSettings:
    """When the coach writes the weekly review (default: Sunday 19:00 local time)."""
    return await service.review_settings()


@router.put("/review-settings")
async def update_review_settings(service: ServiceDep, data: ReviewSettings) -> ReviewSettings:
    """Change when the coach writes the weekly review."""
    return await service.update_review_settings(data)


@router.get("/voice")
async def voice_status(service: ServiceDep) -> VoiceStatus:
    """Whether voice messages work (speech recognition is set up); the microphone button shows only then."""
    return await service.voice_status()


@router.post("/transcribe")
async def transcribe(service: ServiceDep, data: TranscribeRequest) -> Transcription:
    """Turn a voice message (audio data URL) into text; the text is not sent to the coach."""
    return await service.transcribe(data)
