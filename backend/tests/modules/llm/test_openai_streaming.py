# SPDX-License-Identifier: AGPL-3.0-only

"""Streaming and forgiving tool calls of the OpenAI-compatible adapter (mocked HTTP with respx)."""

import json
from typing import Any

import httpx
import pytest
import respx

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.modules.llm.adapters.openai_compatible import (
    OpenAICompatibleChatModel,
    ThinkFilter,
    parse_arguments,
)
from halewise.modules.llm.ports import (
    ChatEvent,
    ChatMessage,
    EndpointConfig,
    EndpointKind,
    Finished,
    LLMUnavailable,
    TextDelta,
    ToolDef,
    ToolExecuted,
    ToolSession,
)

BASE = "http://ollama.test:11434/v1"
URL = f"{BASE}/chat/completions"
CONFIG = EndpointConfig(
    endpoint_id="e", kind=EndpointKind.OPENAI_COMPATIBLE, model="qwen3:14b", base_url=BASE
)
WEIGHT_TOOL = ToolDef(
    name="body_add_weight",
    description="Record weight.",
    input_schema={"type": "object", "properties": {"weight_kg": {"type": "number"}}},
    mutates=True,
)


def sse(*chunks: dict[str, Any] | str) -> httpx.Response:
    """A streamed completion: one ``data:`` event per chunk, then ``[DONE]``."""
    lines = [f"data: {chunk if isinstance(chunk, str) else json.dumps(chunk)}\n\n" for chunk in chunks]
    body = "".join(lines) + "data: [DONE]\n\n"
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode())


def text(content: str) -> dict[str, Any]:
    return {"choices": [{"index": 0, "delta": {"content": content}}]}


def call_delta(
    index: int, *, call_id: str | None = None, name: str | None = None, arguments: str = ""
) -> dict[str, Any]:
    function: dict[str, Any] = {"arguments": arguments}
    if name is not None:
        function["name"] = name
    delta: dict[str, Any] = {"index": index, "function": function}
    if call_id is not None:
        delta["id"] = call_id
        delta["type"] = "function"
    return {"choices": [{"index": 0, "delta": {"tool_calls": [delta]}}]}


def answer(content: str = "", tool_calls: list[dict[str, Any]] | None = None) -> httpx.Response:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return httpx.Response(200, json={"choices": [{"message": message}]})


class Recorder:
    """Tool executor that records the calls."""

    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[ToolCall] = []
        self.error = error

    async def __call__(self, call: ToolCall) -> ToolResult:
        self.calls.append(call)
        if self.error is not None:
            raise self.error
        return ToolResult(summary="Gewicht eingetragen", link="/weight")


async def run(executor: Recorder | None = None) -> list[ChatEvent]:
    chat = OpenAICompatibleChatModel(CONFIG)
    session = ToolSession(execute=executor or Recorder())
    return [
        event
        async for event in chat.chat(
            "System", [ChatMessage(role="user", content="82,4 kg")], [WEIGHT_TOOL], session
        )
    ]


def sent(route: respx.Route, number: int) -> dict[str, Any]:
    body: dict[str, Any] = json.loads(route.calls[number].request.content)
    return body


def tool_messages(route: respx.Route, number: int) -> list[dict[str, Any]]:
    return [json.loads(m["content"]) for m in sent(route, number)["messages"] if m["role"] == "tool"]


@respx.mock
async def test_text_arrives_in_deltas_and_reasoning_is_hidden() -> None:
    route = respx.post(URL).mock(
        return_value=sse(text("\n\n<thi"), text("nk>Hmm, kurz nachdenken.</th"), text("ink>Hal"), text("lo!"))
    )
    events = await run()
    assert events == [TextDelta("Hal"), TextDelta("lo!"), Finished(model="openai_compatible:qwen3:14b")]
    assert sent(route, 0)["stream"] is True


@respx.mock
async def test_tool_call_deltas_are_assembled_and_run() -> None:
    route = respx.post(URL).mock(
        side_effect=[
            sse(
                call_delta(0, call_id="call_1", name="body_add_weight"),
                call_delta(0, arguments='{"weight'),
                call_delta(0, arguments='_kg": 82.4}'),
                {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
            ),
            sse(text("Eingetragen.")),
        ]
    )
    executor = Recorder()
    events = await run(executor)
    assert executor.calls == [ToolCall(name="body_add_weight", arguments={"weight_kg": 82.4})]
    assert isinstance(events[0], ToolExecuted)
    assert events[1] == TextDelta("Eingetragen.")
    second = sent(route, 1)["messages"]
    assert second[-2]["tool_calls"] == [
        {
            "id": "call_1",
            "type": "function",
            "function": {"name": "body_add_weight", "arguments": '{"weight_kg": 82.4}'},
        }
    ]
    assert second[-1]["tool_call_id"] == "call_1"


@respx.mock
async def test_text_of_several_rounds_is_separated() -> None:
    respx.post(URL).mock(
        side_effect=[
            sse(
                text("Ich trage das ein."), call_delta(0, call_id="a", name="body_add_weight", arguments="{}")
            ),
            sse(text("Erledigt.")),
        ]
    )
    events = await run()
    texts = [event.text for event in events if isinstance(event, TextDelta)]
    assert texts == ["Ich trage das ein.", "\n\n", "Erledigt."]


@respx.mock
async def test_invalid_arguments_go_back_to_the_model_with_the_schema() -> None:
    route = respx.post(URL).mock(
        side_effect=[
            sse(call_delta(0, call_id="a", name="body_add_weight", arguments='{"weight_kg": 82,4')),
            sse(text("Entschuldige, nochmal.")),
        ]
    )
    executor = Recorder()
    events = await run(executor)
    assert executor.calls == []
    assert TextDelta("Entschuldige, nochmal.") in events
    [error] = tool_messages(route, 1)
    assert "arguments are not valid JSON" in error["error"]
    assert "Call body_add_weight again" in error["error"]
    assert error["schema"] == WEIGHT_TOOL.input_schema


@respx.mock
async def test_missing_ids_and_arguments_are_filled_in() -> None:
    route = respx.post(URL).mock(
        side_effect=[
            answer(tool_calls=[{"type": "function", "function": {"name": "body_add_weight"}}]),
            answer("Ok."),
        ]
    )
    executor = Recorder()
    await run(executor)
    assert executor.calls == [ToolCall(name="body_add_weight", arguments={})]
    messages = sent(route, 1)["messages"]
    call_id = messages[-2]["tool_calls"][0]["id"]
    assert call_id
    assert messages[-1]["tool_call_id"] == call_id


@respx.mock
async def test_a_crashing_tool_becomes_a_readable_error() -> None:
    route = respx.post(URL).mock(
        side_effect=[
            answer(tool_calls=[{"id": "a", "function": {"name": "body_add_weight", "arguments": "{}"}}]),
            answer("Das ging leider nicht."),
        ]
    )
    events = await run(Recorder(error=RuntimeError("boom")))
    assert TextDelta("Das ging leider nicht.") in events
    assert tool_messages(route, 1) == [
        {"error": "body_add_weight failed with an internal error; do not retry it"}
    ]


@respx.mock
async def test_a_tool_call_without_name_is_reported() -> None:
    route = respx.post(URL).mock(
        side_effect=[answer(tool_calls=[{"id": "a", "function": {"arguments": "{}"}}]), answer("Ok.")]
    )
    await run()
    assert tool_messages(route, 1) == [
        {"error": "the tool call has no name; available tools: body_add_weight"}
    ]


@respx.mock
async def test_a_server_that_rejects_streaming_is_asked_without_it() -> None:
    route = respx.post(URL).mock(
        side_effect=[
            httpx.Response(400, json={"error": {"message": "stream not supported"}}),
            answer(tool_calls=[{"id": "a", "function": {"name": "body_add_weight", "arguments": "{}"}}]),
            answer("Fertig."),
        ]
    )
    events = await run()
    assert TextDelta("Fertig.") in events
    assert [sent(route, number)["stream"] for number in range(3)] == [True, False, False]


@respx.mock
async def test_an_error_inside_the_stream_is_unavailable() -> None:
    respx.post(URL).mock(return_value=sse(text("Hal"), {"error": {"message": "model crashed"}}))
    with pytest.raises(LLMUnavailable, match="model crashed"):
        await run()


@respx.mock
async def test_an_unknown_model_reports_the_server_message() -> None:
    respx.post(URL).mock(
        return_value=httpx.Response(
            404, json={"error": {"message": 'model "qwen3:14b" not found, try pulling it first'}}
        )
    )
    with pytest.raises(LLMUnavailable, match="try pulling it first"):
        await run()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, {}),
        ("", {}),
        ("  ", {}),
        ('{"a": 1}', {"a": 1}),
        ({"a": 1}, {"a": 1}),
        ('"{\\"a\\": 1}"', {"a": 1}),
        ('```json\n{"a": 1}\n```', {"a": 1}),
        ('Here you go: {"a": 1}', {"a": 1}),
    ],
)
def test_parse_arguments_forgives_common_slips(raw: object, expected: dict[str, Any]) -> None:
    assert parse_arguments(raw) == expected


@pytest.mark.parametrize("raw", ["[1, 2]", '{"a": ', "42", 42])
def test_parse_arguments_rejects_non_objects(raw: object) -> None:
    with pytest.raises(ValueError, match="JSON"):
        parse_arguments(raw)


def test_think_filter_handles_split_tags_and_unclosed_blocks() -> None:
    think = ThinkFilter()
    out = think.feed("a<") + think.feed("think>x</think>b<t") + think.feed("ag>")
    assert out + think.flush() == "ab<tag>"
    unclosed = ThinkFilter()
    assert unclosed.feed("<think>still thinking") + unclosed.flush() == ""


@respx.mock
@pytest.mark.parametrize("value", [False, "false", "0", "off"])
async def test_streaming_can_be_switched_off(value: object) -> None:
    route = respx.post(URL).mock(return_value=answer("Hallo."))
    config = EndpointConfig(
        endpoint_id="e",
        kind=EndpointKind.OPENAI_COMPATIBLE,
        model="qwen3:14b",
        base_url=BASE,
        options={"openai_stream": value},
    )
    chat = OpenAICompatibleChatModel(config)
    session = ToolSession(execute=Recorder())
    events = [event async for event in chat.chat("S", [ChatMessage(role="user", content="x")], [], session)]
    assert events[0] == TextDelta("Hallo.")
    assert sent(route, 0)["stream"] is False
