# SPDX-License-Identifier: AGPL-3.0-only

"""Contract of the ``llm.ChatModel`` and ``llm.Transcriber`` ports, checked against every adapter (no network).

Every chat adapter, asked to log "82,4 kg" with ``body_add_weight`` offered, must report the executed tool as a
``ToolExecuted`` event, stream some text and end with exactly one ``Finished`` that names the model. Every
transcriber must turn WebM and MP4 recordings into stripped text.
"""

import json
from collections.abc import Callable, Iterator

import httpx
import pytest
import respx

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import RateLimitedError
from halewise.core.registry import ADAPTERS
from halewise.modules.llm.adapters.fake import FakeChatModel, FakeTranscriber
from halewise.modules.llm.adapters.openai_compatible import OpenAICompatibleChatModel
from halewise.modules.llm.adapters.whisper import WhisperTranscriber
from halewise.modules.llm.ports import (
    CHAT_KINDS,
    PORT_CHAT_MODEL,
    PORT_TRANSCRIBER,
    TRANSCRIBE_KINDS,
    ChatMessage,
    ChatModel,
    EndpointConfig,
    EndpointKind,
    Finished,
    RateLimited,
    TextDelta,
    ToolDef,
    ToolExecuted,
    ToolSession,
    Transcriber,
)

WEIGHT_TOOL = ToolDef(
    name="body_add_weight",
    description="Record weight.",
    input_schema={"type": "object", "properties": {"weight_kg": {"type": "number"}}},
    mutates=True,
)
RESULT = ToolResult(
    summary="Gewicht 82,4 kg eingetragen",
    undo=ToolCall(name="body_delete_weight", arguments={"measurement_id": "m1"}),
    link="/weight",
)
BASE = "http://vllm.test/v1"


async def execute(call: ToolCall) -> ToolResult:
    assert call == ToolCall(name="body_add_weight", arguments={"weight_kg": 82.4})
    return RESULT


SESSION = ToolSession(execute=execute)


def fake_model() -> ChatModel:
    return FakeChatModel(EndpointConfig(endpoint_id="f", kind=EndpointKind.FAKE))


def openai_model() -> ChatModel:
    tool_call = {
        "id": "c1",
        "type": "function",
        "function": {"name": "body_add_weight", "arguments": json.dumps({"weight_kg": 82.4})},
    }
    respx.post(f"{BASE}/chat/completions").mock(
        side_effect=[
            httpx.Response(200, json={"choices": [{"message": {"content": "", "tool_calls": [tool_call]}}]}),
            httpx.Response(200, json={"choices": [{"message": {"content": "Erledigt."}}]}),
        ]
    )
    return OpenAICompatibleChatModel(
        EndpointConfig(endpoint_id="o", kind=EndpointKind.OPENAI_COMPATIBLE, model="llama", base_url=BASE)
    )


FACTORIES: dict[str, Callable[[], ChatModel]] = {
    "fake": fake_model,
    "openai_compatible": openai_model,
}


@pytest.fixture
def mocked_http() -> Iterator[None]:
    with respx.mock:
        yield


def test_every_adapter_is_registered() -> None:
    assert {entry.name for entry in ADAPTERS.entries(PORT_CHAT_MODEL)} == {kind.value for kind in CHAT_KINDS}
    assert {entry.name for entry in ADAPTERS.entries(PORT_TRANSCRIBER)} == {
        kind.value for kind in TRANSCRIBE_KINDS
    }
    assert set(EndpointKind) == CHAT_KINDS | TRANSCRIBE_KINDS


def test_every_transcriber_offers_transcribe() -> None:
    for entry in ADAPTERS.entries(PORT_TRANSCRIBER):
        assert callable(getattr(entry.factory, "transcribe", None)), f"{entry.name} lacks transcribe"


WHISPER_BASE = "http://whisper.test/v1"
TRANSCRIBERS: dict[str, Callable[[], Transcriber]] = {
    "fake": lambda: FakeTranscriber(EndpointConfig(endpoint_id="f", kind=EndpointKind.FAKE)),
    "whisper": lambda: WhisperTranscriber(
        EndpointConfig(endpoint_id="w", kind=EndpointKind.WHISPER, base_url=WHISPER_BASE)
    ),
}


@pytest.mark.parametrize("kind", list(TRANSCRIBERS))
@pytest.mark.usefixtures("mocked_http")
async def test_adapter_fulfils_the_transcribe_contract(kind: str) -> None:
    respx.post(f"{WHISPER_BASE}/audio/transcriptions").mock(
        return_value=httpx.Response(200, json={"text": " Ich wiege heute 82,4 kg. "})
    )
    model = TRANSCRIBERS[kind]()
    assert model.name.startswith(f"{kind}:")
    for mime in ("audio/webm", "audio/mp4"):
        text = await model.transcribe(b"audio", mime, "de")
        assert text == text.strip()
        assert "82,4" in text


def test_every_adapter_offers_chat_and_structured_answers() -> None:
    for entry in ADAPTERS.entries(PORT_CHAT_MODEL):
        for method in ("chat", "answer_json"):
            assert callable(getattr(entry.factory, method, None)), f"{entry.name} lacks {method}"


@pytest.mark.parametrize("kind", list(FACTORIES))
@pytest.mark.usefixtures("mocked_http")
async def test_adapter_fulfils_the_chat_contract(kind: str) -> None:
    model = FACTORIES[kind]()
    assert model.name.startswith(f"{kind}:")
    events = [
        event
        async for event in model.chat(
            "Du bist Halewise.", [ChatMessage(role="user", content="82,4 kg")], [WEIGHT_TOOL], SESSION
        )
    ]
    executed = [event for event in events if isinstance(event, ToolExecuted)]
    assert executed == [
        ToolExecuted(call=ToolCall(name="body_add_weight", arguments={"weight_kg": 82.4}), result=RESULT)
    ]
    assert "".join(event.text for event in events if isinstance(event, TextDelta)).strip()
    assert isinstance(events[-1], Finished)
    assert sum(isinstance(event, Finished) for event in events) == 1
    assert events[-1].model == model.name


def test_rate_limited_is_a_core_rate_limit_error() -> None:
    error = RateLimited(retry_after_s=60)
    assert isinstance(error, RateLimitedError)
    assert error.status == 429
    assert error.retry_after_s == 60
