# SPDX-License-Identifier: AGPL-3.0-only

"""Coach: sessions, a turn with the fake model (tools, action cards, notices) and undo."""

from collections.abc import AsyncIterator, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from halewise.contracts.stream import (
    DataActionMessagePart,
    DataActionPart,
    DataNoticePart,
    DataStatusPart,
    ErrorPart,
    StartPart,
    StepStartMessagePart,
    TextDeltaPart,
    TextMessagePart,
    UIMessage,
    decode_stream,
)
from halewise.contracts.tools import ToolCall
from halewise.modules.coach.prompt import system_prompt
from halewise.modules.coach.service import title_from, to_chat_message
from halewise.modules.llm.adapters.fake import FakeReply, scripted
from halewise.modules.llm.ports import (
    GERMAN_PROMPT_MARKER,
    ChatEvent,
    ChatMessage,
    Finished,
    TextDelta,
    ToolDef,
    ToolSession,
)
from halewise.modules.llm.service import LLMServiceImpl


class ToolProbe:
    """Chat model that records the tools the coach offers and runs one through the session."""

    name = "probe:tools"

    def __init__(self) -> None:
        self.offered: set[str] = set()
        self.summary: str | None = None

    async def chat(
        self, system: str, messages: Sequence[ChatMessage], tools: Sequence[ToolDef], session: ToolSession
    ) -> AsyncIterator[ChatEvent]:
        self.offered = {tool.name for tool in tools}
        result = await session.execute(ToolCall(name="body_get_trend", arguments={}))
        self.summary = result.summary
        yield TextDelta("ok")
        yield Finished(model=self.name)


async def new_session(client: AsyncClient) -> str:
    created = await client.post("/api/coach/sessions", json={})
    assert created.status_code == 201, created.text
    return created.json()["id"]


async def send(client: AsyncClient, session_id: str, text: str, message_id: str | None = None) -> Any:
    body = {"clientMessageId": message_id or uuid4().hex, "text": text}
    return await client.post(f"/api/coach/sessions/{session_id}/turns", json=body)


async def test_weight_message_streams_an_action_card_and_logs_the_weight(client: AsyncClient) -> None:
    session_id = await new_session(client)
    response = await send(client, session_id, "82,4 kg")
    assert response.status_code == 200
    assert response.headers["x-vercel-ai-ui-message-stream"] == "v1"
    stream = decode_stream(response.content)
    assert stream.done
    types = [part.type for part in stream.parts]
    assert types[:3] == ["start", "start-step", "data-status"]
    assert types[-2:] == ["finish-step", "finish"]
    (action,) = [part for part in stream.parts if isinstance(part, DataActionPart)]
    assert action.data.tool == "body_add_weight"
    assert action.data.summary == "Weight 82.4 kg logged"
    assert action.data.link == "/weight"
    assert action.data.undo is not None
    assert action.data.undo.name == "body_delete_weight"
    text = "".join(part.delta for part in stream.parts if isinstance(part, TextDeltaPart))
    assert text.startswith("Done: Weight 82.4 kg logged")

    measurement_id = action.data.undo.arguments["measurement_id"]
    weights = (await client.get("/api/body/weights")).json()
    assert measurement_id in [item["id"] for item in weights]

    messages = [
        UIMessage.model_validate(item)
        for item in (await client.get(f"/api/coach/sessions/{session_id}/messages")).json()
    ]
    assert [message.role for message in messages] == ["user", "assistant"]
    start = stream.parts[0]
    assert isinstance(start, StartPart)
    assert messages[1].id == start.message_id
    assert messages[1].metadata is not None
    assert messages[1].metadata.model == "fake:regeln"
    assert isinstance(messages[1].parts[0], StepStartMessagePart)
    assert any(isinstance(part, DataActionMessagePart) for part in messages[1].parts)
    assert any(isinstance(part, TextMessagePart) for part in messages[1].parts)

    sessions = (await client.get("/api/coach/sessions")).json()
    assert sessions[0]["id"] == session_id
    assert sessions[0]["title"] == "82,4 kg"


@pytest.mark.usefixtures("german")
async def test_a_german_user_gets_german_cards_answers_and_errors(client: AsyncClient) -> None:
    session_id = await new_session(client)
    stream = decode_stream((await send(client, session_id, "82,4 kg")).content)
    status = next(part for part in stream.parts if isinstance(part, DataStatusPart))
    assert status.data.label == "Denke nach …"
    (action,) = [part for part in stream.parts if isinstance(part, DataActionPart)]
    assert action.data.summary == "Gewicht 82,4 kg eingetragen"
    text = "".join(part.delta for part in stream.parts if isinstance(part, TextDeltaPart))
    assert text.startswith("Erledigt: Gewicht 82,4 kg eingetragen")
    with scripted(FakeReply(rate_limit_s=3600)):
        limited = decode_stream((await send(client, session_id, "Hallo")).content)
    (notice,) = [part for part in limited.parts if isinstance(part, DataNoticePart)]
    assert notice.data.text.startswith("Der Trainer pausiert bis ")
    missing = await client.get(f"/api/coach/sessions/{uuid4()}/messages")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Dieses Gespräch gibt es nicht."


async def test_undo_reverts_the_change_and_marks_the_card(client: AsyncClient) -> None:
    session_id = await new_session(client)
    stream = decode_stream((await send(client, session_id, "Ich wiege 77,7")).content)
    start = stream.parts[0]
    assert isinstance(start, StartPart)
    (action,) = [part for part in stream.parts if isinstance(part, DataActionPart)]
    assert action.data.undo is not None
    body = {"call": action.data.undo.model_dump(), "messageId": start.message_id, "actionId": action.id}

    undone = await client.post("/api/coach/actions/undo", json=body)
    assert undone.status_code == 200, undone.text
    assert undone.json()["summary"] == "Weight entry deleted"
    weights = (await client.get("/api/body/weights")).json()
    assert action.data.undo.arguments["measurement_id"] not in [item["id"] for item in weights]

    messages = (await client.get(f"/api/coach/sessions/{session_id}/messages")).json()
    card = next(part for part in messages[1]["parts"] if part["type"] == "data-action")
    assert card["data"]["undone"] is True

    again = await client.post("/api/coach/actions/undo", json=body)
    assert again.status_code == 409


async def test_undo_rejects_a_call_that_does_not_belong_to_the_card(client: AsyncClient) -> None:
    session_id = await new_session(client)
    stream = decode_stream((await send(client, session_id, "80 kg")).content)
    start = stream.parts[0]
    assert isinstance(start, StartPart)
    (action,) = [part for part in stream.parts if isinstance(part, DataActionPart)]
    wrong = ToolCall(name="body_delete_weight", arguments={"measurement_id": str(uuid4())})
    response = await client.post(
        "/api/coach/actions/undo",
        json={"call": wrong.model_dump(), "messageId": start.message_id, "actionId": action.id},
    )
    assert response.status_code == 409


async def test_rate_limit_becomes_a_notice_with_the_time(client: AsyncClient) -> None:
    session_id = await new_session(client)
    with scripted(FakeReply(rate_limit_s=3600)):
        stream = decode_stream((await send(client, session_id, "Hallo")).content)
    (notice,) = [part for part in stream.parts if isinstance(part, DataNoticePart)]
    assert notice.data.kind == "warning"
    assert notice.data.retry_after_s == 3600
    assert notice.data.text.startswith("The trainer pauses until ")
    assert [part.type for part in stream.parts][-2:] == ["finish-step", "finish"]
    messages = (await client.get(f"/api/coach/sessions/{session_id}/messages")).json()
    assert [message["role"] for message in messages] == ["user"]


async def test_unavailable_model_becomes_an_error_part(client: AsyncClient) -> None:
    session_id = await new_session(client)
    with scripted(FakeReply(unavailable="Kein Modell erreichbar.")):
        stream = decode_stream((await send(client, session_id, "Hallo")).content)
    errors = [part for part in stream.parts if isinstance(part, ErrorPart)]
    assert [error.error_text for error in errors] == ["Kein Modell erreichbar."]


async def test_read_only_tools_show_a_status_instead_of_a_card(client: AsyncClient) -> None:
    session_id = await new_session(client)
    reply = FakeReply(
        text="Dein Trend sieht gut aus.", tool_calls=(ToolCall(name="body_get_trend", arguments={"days": 7}),)
    )
    with scripted(reply):
        stream = decode_stream((await send(client, session_id, "Wie ist mein Trend?")).content)
    assert not any(isinstance(part, DataActionPart) for part in stream.parts)
    statuses = [part for part in stream.parts if isinstance(part, DataStatusPart)]
    assert statuses[-1].data.phase == "tool"


async def test_turn_errors_before_the_stream_are_problems(client: AsyncClient) -> None:
    missing = await send(client, str(uuid4()), "Hallo")
    assert missing.status_code == 404
    session_id = await new_session(client)
    first = await send(client, session_id, "Hallo", message_id="m-1")
    assert first.status_code == 200
    duplicate = await send(client, session_id, "Hallo", message_id="m-1")
    assert duplicate.status_code == 409
    deleted = await client.delete(f"/api/coach/sessions/{session_id}", headers={"X-Halewise": "1"})
    assert deleted.status_code == 204
    assert (await client.get(f"/api/coach/sessions/{session_id}/messages")).status_code == 404


async def test_history_is_sent_to_the_model(client: AsyncClient) -> None:
    session_id = await new_session(client)
    await send(client, session_id, "Hallo")
    with scripted(FakeReply(text="ok")):
        await send(client, session_id, "Und jetzt?")
    messages = (await client.get(f"/api/coach/sessions/{session_id}/messages")).json()
    assert [message["role"] for message in messages] == ["user", "assistant", "user", "assistant"]


def test_system_prompt_names_the_day_and_the_rules() -> None:
    prompt = system_prompt(datetime(2026, 10, 30, 14, 5, tzinfo=UTC), "Europe/Berlin", "Goal: 80 kg")
    assert "You are Halewise" in prompt
    assert "Today is Friday, 2026-10-30; it is 14:05" in prompt
    assert "log it right away with the tools" in prompt
    assert "Answer in English" in prompt
    assert prompt.rstrip().endswith("What you know about the person:\nGoal: 80 kg")
    assert GERMAN_PROMPT_MARKER not in prompt


def test_the_german_system_prompt_asks_for_german_answers() -> None:
    prompt = system_prompt(datetime(2026, 10, 30, 14, 5, tzinfo=UTC), "Europe/Berlin", "Ziel: 80 kg", "de")
    assert "Du bist Halewise" in prompt
    assert "Freitag, der 30.10.2026; es ist 14:05 Uhr" in prompt
    assert "trage es sofort mit den Werkzeugen ein" in prompt
    assert GERMAN_PROMPT_MARKER in prompt  # the fake model and adapters answer in German
    assert prompt.rstrip().endswith("Was du über die Person weißt:\nZiel: 80 kg")


def test_messages_become_model_history() -> None:
    message = UIMessage.model_validate(
        {
            "id": "a",
            "role": "assistant",
            "parts": [
                {"type": "step-start"},
                {"type": "text", "text": "Erledigt."},
                {
                    "type": "data-action",
                    "id": "action-1",
                    "data": {
                        "tool": "body_add_weight",
                        "summary": "Gewicht 82,4 kg eingetragen",
                        "undone": True,
                    },
                },
            ],
        }
    )
    assert to_chat_message(message) == ChatMessage(
        role="assistant",
        content="Erledigt.\n\n[Action body_add_weight: Gewicht 82,4 kg eingetragen – undone by the user]",
    )
    assert title_from("  Heute   habe ich " + "x" * 80).endswith("…")


async def test_the_model_gets_every_tool_and_can_run_them(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    probes: list[ToolProbe] = []

    async def model(self: LLMServiceImpl, role: str = "coach") -> ToolProbe:
        probes.append(ToolProbe())
        return probes[-1]

    monkeypatch.setattr(LLMServiceImpl, "model", model)
    session_id = await new_session(client)
    stream = decode_stream((await send(client, session_id, "Hallo")).content)
    assert stream.done
    (probe,) = probes
    assert probe.offered >= {"body_add_weight", "body_get_trend", "foods_search"}
    assert probe.summary


async def test_unknown_food_is_created_and_logged(client: AsyncClient) -> None:
    """The flow the prompt asks for when foods_search finds nothing (the user gives the values)."""
    session_id = await new_session(client)
    name = f"Haus-Bohnen {uuid4().hex[:6]}"
    reply = FakeReply(
        text="Eingetragen.",
        tool_calls=(
            ToolCall(name="foods_search", arguments={"query": name}),
            ToolCall(
                name="foods_create",
                arguments={
                    "name": name,
                    "kcal": 120,
                    "protein": 8,
                    "micros": {"iron": 2.0},
                    "source_url": "https://example.org/bohnen",
                },
            ),
            ToolCall(name="nutrition_add_entry", arguments={"food": name, "amount_g": 100}),
        ),
    )
    with scripted(reply):
        stream = decode_stream((await send(client, session_id, f"füge 100 g {name} hinzu")).content)
    cards = [part.data for part in stream.parts if isinstance(part, DataActionPart)]
    assert [card.tool for card in cards] == ["foods_create", "nutrition_add_entry"]
    assert "source: https://example.org/bohnen" in cards[0].summary
    assert cards[1].summary.startswith(f"Logged: 100 g {name}")


class PhotoProbe:
    """Chat model that records the messages it gets."""

    name = "probe:photo"

    def __init__(self) -> None:
        self.messages: list[ChatMessage] = []

    async def chat(
        self, system: str, messages: Sequence[ChatMessage], tools: Sequence[ToolDef], session: ToolSession
    ) -> AsyncIterator[ChatEvent]:
        self.messages = list(messages)
        yield TextDelta("Das ist ein Soja-Joghurt.")
        yield Finished(model=self.name)


async def test_a_photo_reaches_the_model_but_is_not_stored(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe = PhotoProbe()

    async def model(self: LLMServiceImpl, role: str = "coach") -> PhotoProbe:
        return probe

    monkeypatch.setattr(LLMServiceImpl, "model", model)
    session_id = await new_session(client)
    photo = "data:image/jpeg;base64,/9j/QUJD"
    body = {"clientMessageId": uuid4().hex, "text": "Trag 1 Packung davon ein.", "image": photo}
    response = await client.post(f"/api/coach/sessions/{session_id}/turns", json=body)
    assert decode_stream(response.content).done

    assert probe.messages[-1] == ChatMessage(
        role="user", content="Trag 1 Packung davon ein.\n\n(photo attached)", images=[photo]
    )
    stored = (await client.get(f"/api/coach/sessions/{session_id}/messages")).json()
    assert stored[0]["parts"] == [{"type": "text", "text": "Trag 1 Packung davon ein.\n\n(photo attached)"}]
    assert "base64" not in str(stored)

    # the next turn sends only the note, not the photo again
    await send(client, session_id, "Danke")
    assert [message.images for message in probe.messages] == [[], [], []]


async def test_a_turn_rejects_something_that_is_no_image(client: AsyncClient) -> None:
    session_id = await new_session(client)
    body = {"clientMessageId": uuid4().hex, "text": "Hallo", "image": "data:text/html;base64,PGI+"}
    response = await client.post(f"/api/coach/sessions/{session_id}/turns", json=body)
    assert response.status_code == 422


async def test_todays_session_endpoint_returns_the_same_chat_twice(client: AsyncClient) -> None:
    first = await client.post("/api/coach/sessions/today", headers={"X-Halewise": "1"})
    second = await client.post("/api/coach/sessions/today", headers={"X-Halewise": "1"})
    assert first.status_code == second.status_code == 200, first.text
    assert first.json()["id"] == second.json()["id"]
