# SPDX-License-Identifier: AGPL-3.0-only

"""The OpenAI-compatible adapter (Ollama, vLLM) with a mocked HTTP server (respx)."""

import json
from typing import Any

import httpx
import pytest
import respx

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError
from halewise.modules.llm.adapters.openai_compatible import OpenAICompatibleChatModel
from halewise.modules.llm.ports import (
    ChatMessage,
    EndpointConfig,
    EndpointKind,
    Finished,
    LLMUnavailable,
    RateLimited,
    TextDelta,
    ToolDef,
    ToolExecuted,
    ToolSession,
)

BASE = "http://ollama.test:11434/v1"
CONFIG = EndpointConfig(
    endpoint_id="e", kind=EndpointKind.OPENAI_COMPATIBLE, model="qwen3:14b", base_url=BASE
)
WEIGHT_TOOL = ToolDef(
    name="body_add_weight",
    description="Record weight.",
    input_schema={"type": "object", "properties": {"weight_kg": {"type": "number"}}},
    mutates=True,
)


def answer(content: str = "", tool_calls: list[dict[str, Any]] | None = None) -> httpx.Response:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return httpx.Response(200, json={"choices": [{"message": message}]})


def call(name: str, arguments: str, call_id: str = "c1") -> dict[str, Any]:
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}


@respx.mock
async def test_tool_loop_runs_tools_and_reports_them() -> None:
    route = respx.post(f"{BASE}/chat/completions").mock(
        side_effect=[
            answer(tool_calls=[call("body_add_weight", '{"weight_kg": 82.4}')]),
            answer("Eingetragen!"),
        ]
    )
    executed: list[ToolCall] = []

    async def execute(tool_call: ToolCall) -> ToolResult:
        executed.append(tool_call)
        return ToolResult(summary="Gewicht 82,4 kg eingetragen", link="/weight")

    chat = OpenAICompatibleChatModel(CONFIG)
    events = [
        event
        async for event in chat.chat(
            "System",
            [ChatMessage(role="user", content="82,4 kg")],
            [WEIGHT_TOOL],
            ToolSession(execute=execute),
        )
    ]

    assert executed == [ToolCall(name="body_add_weight", arguments={"weight_kg": 82.4})]
    assert isinstance(events[0], ToolExecuted)
    assert events[1:] == [TextDelta("Eingetragen!"), Finished(model="openai_compatible:qwen3:14b")]
    first = json.loads(route.calls[0].request.content)
    assert first["model"] == "qwen3:14b"
    assert first["messages"][0] == {"role": "system", "content": "System"}
    assert first["tools"][0]["function"]["name"] == "body_add_weight"
    second = json.loads(route.calls[1].request.content)
    assert second["messages"][-1]["role"] == "tool"
    assert json.loads(second["messages"][-1]["content"])["summary"] == "Gewicht 82,4 kg eingetragen"


@respx.mock
async def test_failed_and_unknown_tools_are_reported_back_to_the_model() -> None:
    route = respx.post(f"{BASE}/chat/completions").mock(
        side_effect=[
            answer(tool_calls=[call("body_add_weight", "{}", "a"), call("shell_exec", "{}", "b")]),
            answer("Das ging nicht."),
        ]
    )

    async def execute(tool_call: ToolCall) -> ToolResult:
        raise NotFoundError("gibt es nicht")

    chat = OpenAICompatibleChatModel(CONFIG)
    events = [
        event
        async for event in chat.chat(
            "S", [ChatMessage(role="user", content="x")], [WEIGHT_TOOL], ToolSession(execute=execute)
        )
    ]
    assert not any(isinstance(event, ToolExecuted) for event in events)
    tool_messages = [m for m in json.loads(route.calls[1].request.content)["messages"] if m["role"] == "tool"]
    assert [json.loads(m["content"])["error"] for m in tool_messages] == [
        "gibt es nicht",
        "unknown tool 'shell_exec'; available tools: body_add_weight",
    ]


@respx.mock
async def test_http_429_becomes_rate_limited() -> None:
    respx.post(f"{BASE}/chat/completions").mock(
        return_value=httpx.Response(429, headers={"Retry-After": "30"})
    )
    chat = OpenAICompatibleChatModel(CONFIG)
    with pytest.raises(RateLimited) as caught:
        async for _ in chat.chat(
            "S", [ChatMessage(role="user", content="x")], [], ToolSession(execute=_unused)
        ):
            pass
    assert caught.value.retry_after_s == 30


@respx.mock
async def test_unreachable_server_is_unavailable() -> None:
    respx.post(f"{BASE}/chat/completions").mock(side_effect=httpx.ConnectError("refused"))
    chat = OpenAICompatibleChatModel(CONFIG)
    with pytest.raises(LLMUnavailable, match="not reachable"):
        async for _ in chat.chat(
            "S", [ChatMessage(role="user", content="x")], [], ToolSession(execute=_unused)
        ):
            pass


def test_base_url_and_model_are_required() -> None:
    with pytest.raises(LLMUnavailable):
        OpenAICompatibleChatModel(
            EndpointConfig(endpoint_id="e", kind=EndpointKind.OPENAI_COMPATIBLE, model="m")
        )


async def _unused(tool_call: ToolCall) -> ToolResult:
    raise AssertionError("no tools expected")


@respx.mock
async def test_photos_become_image_url_parts() -> None:
    route = respx.post(f"{BASE}/chat/completions").mock(return_value=answer("Ein Joghurt."))
    photo = "data:image/png;base64,QUJD"
    messages = [
        ChatMessage(role="assistant", content="Hallo!"),
        ChatMessage(role="user", content="Was ist das?", images=[photo]),
    ]
    events = [
        event
        async for event in OpenAICompatibleChatModel(CONFIG).chat(
            "System", messages, [], ToolSession(execute=_unused)
        )
    ]

    assert events[0] == TextDelta("Ein Joghurt.")
    sent = json.loads(route.calls[0].request.content)["messages"]
    assert sent[1] == {"role": "assistant", "content": "Hallo!"}
    assert sent[2] == {
        "role": "user",
        "content": [
            {"type": "text", "text": "Was ist das?"},
            {"type": "image_url", "image_url": {"url": photo}},
        ],
    }
