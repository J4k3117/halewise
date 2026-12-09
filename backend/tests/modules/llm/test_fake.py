# SPDX-License-Identifier: AGPL-3.0-only

"""Rules and scripting of the fake chat model."""

import pytest

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError
from halewise.core.i18n import Text
from halewise.modules.llm.adapters.fake import (
    GREETING,
    FakeChatModel,
    FakeReply,
    find_weight,
    rule_calls,
    scripted,
)
from halewise.modules.llm.ports import (
    GERMAN_PROMPT_MARKER,
    ChatMessage,
    Finished,
    LLMUnavailable,
    RateLimited,
    TextDelta,
    ToolDef,
    ToolExecuted,
    ToolSession,
)

WEIGHT = ToolDef(name="body_add_weight", description="", input_schema={"type": "object"}, mutates=True)
FOOD = ToolDef(
    name="nutrition_add_entry",
    description="",
    input_schema={"type": "object", "properties": {"food": {"type": "string"}, "grams": {"type": "number"}}},
    mutates=True,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("82,4 kg", 82.4),
        ("Ich wiege heute 81.9", 81.9),
        ("Gewicht: 80", 80.0),
        ("I weigh 81.5 today", 81.5),
        ("82,4", 82.4),
        ("Ich habe 5 kg abgenommen", None),
        ("Wie geht's?", None),
    ],
)
def test_weights_are_found(text: str, expected: float | None) -> None:
    assert find_weight(text) == expected


def test_food_uses_the_tool_schema() -> None:
    assert rule_calls("Ich habe 200 g Skyr gegessen", [WEIGHT, FOOD]) == [
        ToolCall(name="nutrition_add_entry", arguments={"grams": 200.0, "food": "Skyr"})
    ]
    assert rule_calls("Ich habe 200 g Skyr gegessen", [WEIGHT]) == []


async def _chat(text: str, tools: list[ToolDef], execute: ToolSession, system: str = "") -> list[object]:
    model = FakeChatModel()
    return [
        event async for event in model.chat(system, [ChatMessage(role="user", content=text)], tools, execute)
    ]


async def test_weight_message_runs_the_tool() -> None:
    async def execute(call: ToolCall) -> ToolResult:
        return ToolResult(summary="Gewicht 82,4 kg eingetragen")

    events = await _chat("82,4 kg", [WEIGHT], ToolSession(execute=execute))
    assert isinstance(events[0], ToolExecuted)
    text = "".join(event.text for event in events if isinstance(event, TextDelta))
    assert text == "Done: Gewicht 82,4 kg eingetragen. Keep it up!"
    assert events[-1] == Finished(model="fake:regeln")

    german = await _chat("82,4 kg", [WEIGHT], ToolSession(execute=execute), system=GERMAN_PROMPT_MARKER)
    assert "".join(e.text for e in german if isinstance(e, TextDelta)) == (
        "Erledigt: Gewicht 82,4 kg eingetragen. Weiter so!"
    )


async def test_english_food_messages_and_greetings_follow_the_prompt_language() -> None:
    calls: list[ToolCall] = []

    async def execute(call: ToolCall) -> ToolResult:
        calls.append(call)
        return ToolResult(summary="Logged")

    await _chat("ate 200 g skyr", [FOOD], ToolSession(execute=execute))
    assert calls == [ToolCall(name="nutrition_add_entry", arguments={"grams": 200.0, "food": "skyr"})]
    english = await _chat("hello", [], ToolSession(execute=execute))
    assert "".join(e.text for e in english if isinstance(e, TextDelta)) == GREETING.en
    german = await _chat("hallo", [], ToolSession(execute=execute), system=f"... {GERMAN_PROMPT_MARKER} ...")
    assert "".join(e.text for e in german if isinstance(e, TextDelta)) == GREETING.de


async def test_tool_failures_are_explained() -> None:
    async def execute(call: ToolCall) -> ToolResult:
        raise NotFoundError(Text("Broken.", "Kaputt."))

    events = await _chat("82,4 kg", [WEIGHT], ToolSession(execute=execute))
    text = "".join(event.text for event in events if isinstance(event, TextDelta))
    assert text == "Sorry, I could not log that: Broken."
    events = await _chat("82,4 kg", [WEIGHT], ToolSession(execute=execute), system=GERMAN_PROMPT_MARKER)
    text = "".join(event.text for event in events if isinstance(event, TextDelta))
    assert text == "Das konnte ich leider nicht eintragen: Kaputt."


async def test_scripted_replies_come_first() -> None:
    async def execute(call: ToolCall) -> ToolResult:
        return ToolResult(summary="ok")

    session = ToolSession(execute=execute)
    with scripted(FakeReply(text="Eins"), FakeReply(rate_limit_s=60), FakeReply(unavailable="weg")):
        first = await _chat("82 kg", [WEIGHT], session)
        assert [event for event in first if isinstance(event, TextDelta)] == [TextDelta("Eins")]
        with pytest.raises(RateLimited):
            await _chat("x", [], session)
        with pytest.raises(LLMUnavailable, match="weg"):
            await _chat("x", [], session)
    greeting = await _chat("Hallo", [], session)
    assert "Halewise" in "".join(event.text for event in greeting if isinstance(event, TextDelta))
