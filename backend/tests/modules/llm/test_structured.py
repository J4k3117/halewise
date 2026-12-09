# SPDX-License-Identifier: AGPL-3.0-only

"""Structured answers: ``LLM.complete_json`` (parse, check, one retry) and ``answer_json`` of every adapter."""

import json
from typing import Any

import httpx
import pytest
import respx

from halewise.core.runtime import Scope
from halewise.modules.llm.adapters.fake import FakeChatModel, FakeReply, sample_value, scripted
from halewise.modules.llm.adapters.openai_compatible import OpenAICompatibleChatModel
from halewise.modules.llm.ports import (
    LLM,
    ChatMessage,
    EndpointConfig,
    EndpointKind,
    LLMInvalidOutput,
    LLMUnavailable,
    RateLimited,
)
from halewise.modules.llm.schema import validate

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "kcal": {"type": "number", "minimum": 0},
        "confidence": {"enum": ["low", "medium", "high"]},
    },
    "required": ["name", "kcal", "confidence"],
}
GOOD = {"name": "Skyr", "kcal": 126, "confidence": "high"}
PHOTO = "data:image/jpeg;base64,/9j/AAAA"
MESSAGES = [ChatMessage(role="user", content="Schätze diese Mahlzeit.", images=[PHOTO])]
BASE = "http://vllm.test/v1"


# Facade -------------------------------------------------------------------------------------------
async def test_a_valid_answer_is_returned(db_scope: Scope) -> None:
    with scripted(FakeReply(text=f"Gern:\n```json\n{json.dumps(GOOD)}\n```")):
        assert await db_scope.service(LLM).complete_json("Schätze.", MESSAGES, SCHEMA) == GOOD


async def test_an_invalid_answer_is_retried_once(db_scope: Scope, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, list[ChatMessage]]] = []
    original = FakeChatModel.answer_json

    async def spy(self: FakeChatModel, system: str, messages: Any, schema: dict[str, Any]) -> str:
        seen.append((system, list(messages)))
        return await original(self, system, messages, schema)

    monkeypatch.setattr(FakeChatModel, "answer_json", spy)
    with scripted(FakeReply(data={"name": "Skyr", "kcal": "viel"}), FakeReply(data=GOOD)):
        assert await db_scope.service(LLM).complete_json("Schätze.", MESSAGES, SCHEMA, role="fast") == GOOD
    assert len(seen) == 2
    assert seen[0][0] == "Schätze."
    assert "$.kcal: expected number" in seen[1][0]
    assert "$.confidence: missing" in seen[1][0]
    assert seen[1][1] == MESSAGES, "the retry keeps the messages and their photos"


async def test_a_second_invalid_answer_raises_a_clear_error(db_scope: Scope) -> None:
    with (
        scripted(FakeReply(text="Keine Ahnung."), FakeReply(data={"name": "Skyr"})),
        pytest.raises(LLMInvalidOutput) as caught,
    ):
        await db_scope.service(LLM).complete_json("Schätze.", MESSAGES, SCHEMA)
    assert caught.value.errors == ("$.kcal: missing", "$.confidence: missing")
    assert "no valid structured answer" in (caught.value.detail or "")
    assert "keine gültige strukturierte Antwort" in (caught.value.detail_in("de") or "")
    assert isinstance(caught.value, LLMUnavailable)


async def test_a_json_array_is_no_valid_answer(db_scope: Scope) -> None:
    with scripted(FakeReply(text="[1, 2]"), FakeReply(text="[1, 2]")), pytest.raises(LLMInvalidOutput):
        await db_scope.service(LLM).complete_json("Schätze.", MESSAGES, SCHEMA)


async def test_rate_limits_are_not_retried(db_scope: Scope) -> None:
    with scripted(FakeReply(rate_limit_s=60), FakeReply(data=GOOD)), pytest.raises(RateLimited):
        await db_scope.service(LLM).complete_json("Schätze.", MESSAGES, SCHEMA)


async def test_without_a_script_the_demo_fake_answers_a_valid_object(db_scope: Scope) -> None:
    data = await db_scope.service(LLM).complete_json("Schätze.", MESSAGES, SCHEMA)
    assert data == {"name": "", "kcal": 0.0, "confidence": "low"}


@pytest.mark.parametrize(
    "schema",
    [
        SCHEMA,
        {
            "type": "object",
            "properties": {"n": {"type": "integer", "exclusiveMinimum": 0}},
            "required": ["n"],
        },
        {
            "type": "object",
            "properties": {"l": {"type": "array", "minItems": 2, "items": {"type": "string"}}},
            "required": ["l"],
        },
        {
            "type": "object",
            "properties": {"x": {"$ref": "#/$defs/X"}},
            "required": ["x"],
            "$defs": {"X": {"type": ["null", "boolean"]}},
        },
        {
            "type": "object",
            "properties": {"o": {"anyOf": [{"type": "string", "minLength": 2}, {"type": "null"}]}},
            "required": ["o"],
        },
    ],
)
def test_sample_values_match_their_schema(schema: dict[str, Any]) -> None:
    assert validate(sample_value(schema), schema) == []


# OpenAI-compatible --------------------------------------------------------------------------------
def _openai() -> OpenAICompatibleChatModel:
    return OpenAICompatibleChatModel(
        EndpointConfig(endpoint_id="o", kind=EndpointKind.OPENAI_COMPATIBLE, model="qwen", base_url=BASE)
    )


def _answer(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


@respx.mock
async def test_openai_sends_the_schema_as_response_format() -> None:
    route = respx.post(f"{BASE}/chat/completions").mock(return_value=_answer(json.dumps(GOOD)))

    text = await _openai().answer_json("Schätze.", MESSAGES, SCHEMA)

    assert json.loads(text) == GOOD
    body = json.loads(route.calls.last.request.content)
    assert body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "answer", "schema": SCHEMA},
    }
    assert "tools" not in body
    assert body["messages"][0]["role"] == "system"
    assert '"kcal"' in body["messages"][0]["content"]
    assert body["messages"][1]["content"][1] == {"type": "image_url", "image_url": {"url": PHOTO}}


@respx.mock
async def test_openai_retries_without_response_format_when_the_server_rejects_it() -> None:
    route = respx.post(f"{BASE}/chat/completions").mock(
        side_effect=[httpx.Response(400, text="response_format not supported"), _answer("ok")]
    )

    assert await _openai().answer_json("Schätze.", MESSAGES, SCHEMA) == "ok"

    bodies = [json.loads(call.request.content) for call in route.calls]
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]


@respx.mock
async def test_openai_rate_limits_are_raised() -> None:
    respx.post(f"{BASE}/chat/completions").mock(
        return_value=httpx.Response(429, headers={"retry-after": "30"})
    )
    with pytest.raises(RateLimited) as caught:
        await _openai().answer_json("Schätze.", MESSAGES, SCHEMA)
    assert caught.value.retry_after_s == 30
