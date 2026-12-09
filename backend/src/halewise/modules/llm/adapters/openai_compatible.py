# SPDX-License-Identifier: AGPL-3.0-only

"""``llm.ChatModel`` adapter ``openai_compatible``: Ollama, vLLM and other ``/v1/chat/completions`` servers.

The tools are sent as JSON-schema functions. When the model answers with ``tool_calls`` the adapter runs them through
:attr:`~halewise.modules.llm.ports.ToolSession.execute`, appends the results as ``tool`` messages and asks again
(at most :data:`MAX_STEPS` rounds).

Streaming: chat answers are requested with ``stream: true`` (server-sent events). Text deltas are passed on as they
arrive; tool-call deltas are assembled per ``index`` (id, name and the argument string in pieces). A server that
rejects streaming (HTTP 400/422/501) is asked again without it, and the adapter stays non-streaming for the rest of
the chat; a server that ignores ``stream`` and sends one JSON completion is understood as well.

Open models are not always tidy with tool calls, so the adapter is forgiving and never crashes on them:

* missing arguments count as ``{}``; arguments in a code fence, with surrounding text or encoded twice are unpacked;
* arguments that are still no JSON object, unknown tools and failing tools go back to the model as a ``tool``
  message ``{"error": …}`` that says what was wrong (and, for broken arguments, the expected schema), so it can
  correct itself;
* ``<think>…</think>`` blocks that some servers leave in the text are dropped (reasoning is not shown).

Structured answers (:meth:`OpenAICompatibleChatModel.answer_json`, not streamed) send the schema twice: in the system
prompt and as ``response_format: {"type": "json_schema", …}`` (supported by vLLM, recent Ollama and OpenAI). A server
that rejects ``response_format`` (HTTP 400/422) is asked once more without it; the JSON is then taken from the text.

Base URL examples: ``http://ollama:11434/v1`` (Ollama), ``http://vllm:8000/v1`` (vLLM),
``http://192.168.1.20:11434/v1`` (Ollama on another machine).
"""

import contextlib
import json
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

import httpx
import structlog
from pydantic import ValidationError

from halewise.contracts.tools import ToolCall
from halewise.core.clock import Clock
from halewise.core.config import Settings
from halewise.core.errors import HalewiseError
from halewise.core.i18n import Text, tr
from halewise.core.registry import adapter
from halewise.modules.llm.adapters.common import llm_options
from halewise.modules.llm.ports import (
    PORT_CHAT_MODEL,
    ChatEvent,
    ChatMessage,
    EndpointConfig,
    Finished,
    LLMUnavailable,
    RateLimited,
    TextDelta,
    ToolDef,
    ToolExecuted,
    ToolSession,
    prompt_language,
)
from halewise.modules.llm.schema import extract_json, json_instruction

log = structlog.get_logger(__name__)

MAX_STEPS: Final = 8
"""Model calls per chat (each may run several tools)."""

DEFAULT_TIMEOUT_S: Final = 180.0

RESPONSE_FORMAT_REJECTED: Final = frozenset({400, 422})
"""Status codes after which a structured request is repeated without ``response_format``."""

STREAM_REJECTED: Final = frozenset({400, 422, 501})
"""Status codes after which a chat request is repeated without ``stream``."""

THINK_OPEN: Final = "<think>"
THINK_CLOSE: Final = "</think>"


def function_schema(tool: ToolDef) -> dict[str, Any]:
    """Describe a tool as an OpenAI function."""
    return {
        "type": "function",
        "function": {"name": tool.name, "description": tool.description, "parameters": tool.input_schema},
    }


def response_format(schema: dict[str, Any]) -> dict[str, Any]:
    """Return the ``response_format`` that asks for JSON matching ``schema``."""
    return {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}


def message_content(message: ChatMessage) -> str | list[dict[str, Any]]:
    """Plain text, or text plus ``image_url`` parts for a message with photos (vision models)."""
    if not message.images:
        return message.content
    return [
        {"type": "text", "text": message.content},
        *({"type": "image_url", "image_url": {"url": url}} for url in message.images),
    ]


def parse_arguments(raw: object) -> dict[str, Any]:
    """Turn the ``arguments`` of a tool call into a dict, forgiving the usual slips of open models.

    Accepts a JSON object string, an already decoded object, nothing (``None``/``""``: no arguments), a JSON string
    that contains the object again, and an object wrapped in a code fence or surrounding text.

    Raises:
        ValueError: If the arguments are no JSON object; the message says what is wrong.
    """
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return {str(key): value for key, value in raw.items()}
    if not isinstance(raw, str):
        raise ValueError(f"arguments must be a JSON object, got {type(raw).__name__}")
    text = raw.strip()
    if not text:
        return {}
    try:
        value: Any = json.loads(text)
    except json.JSONDecodeError as exc:
        try:
            value = extract_json(text)
        except ValueError:
            raise ValueError(f"arguments are not valid JSON ({exc.msg} at position {exc.pos})") from exc
    if isinstance(value, str):
        return parse_arguments(value)
    if not isinstance(value, dict):
        raise ValueError(f"arguments must be a JSON object, got {type(value).__name__}")
    return {str(key): item for key, item in value.items()}


class ThinkFilter:
    """Drops ``<think>…</think>`` blocks from streamed text (tags may be split across deltas)."""

    def __init__(self) -> None:
        self._buffer = ""
        self._inside = False

    def feed(self, text: str) -> str:
        """Add a delta; return the visible text that is certain so far."""
        self._buffer += text
        visible: list[str] = []
        while self._buffer:
            tag = THINK_CLOSE if self._inside else THINK_OPEN
            index = self._buffer.find(tag)
            if index >= 0:
                if not self._inside:
                    visible.append(self._buffer[:index])
                self._buffer = self._buffer[index + len(tag) :]
                self._inside = not self._inside
                continue
            keep = _partial_suffix(self._buffer, tag)
            if not self._inside:
                visible.append(self._buffer[: len(self._buffer) - keep])
            self._buffer = self._buffer[len(self._buffer) - keep :]
            break
        return "".join(visible)

    def flush(self) -> str:
        """Return what is left at the end (an unclosed block stays hidden)."""
        rest, self._buffer = ("" if self._inside else self._buffer), ""
        return rest


def _partial_suffix(text: str, tag: str) -> int:
    """Length of the longest end of ``text`` that is the start of ``tag``."""
    for length in range(min(len(tag) - 1, len(text)), 0, -1):
        if text.endswith(tag[:length]):
            return length
    return 0


class _VisibleText:
    """The visible answer text of one chat.

    Reasoning is dropped, leading blanks of a round are skipped and rounds are separated by a blank line.
    """

    def __init__(self) -> None:
        self._wrote = False
        self._think = ThinkFilter()
        self._pending = ""
        self._started = False
        self._round: list[str] = []

    def start_round(self) -> None:
        """Begin the text of the next model answer."""
        self._think = ThinkFilter()
        self._pending = ""
        self._started = False
        self._round = []

    def feed(self, raw: str) -> list[str]:
        """Add a raw delta; return the pieces to show."""
        return self._emit(self._think.feed(raw))

    def end_round(self) -> list[str]:
        """Return what is left at the end of the answer."""
        return self._emit(self._think.flush())

    def round_text(self) -> str:
        """The visible text of the current answer."""
        return "".join(self._round)

    def _emit(self, piece: str) -> list[str]:
        if self._started:
            if piece:
                self._round.append(piece)
            return [piece] if piece else []
        self._pending += piece
        if not self._pending.strip():
            return []
        self._started = True
        piece, self._pending = self._pending.lstrip(), ""
        self._round.append(piece)
        out = ["\n\n", piece] if self._wrote else [piece]
        self._wrote = True
        return out


@dataclass(slots=True)
class _PartialCall:
    id: str = ""
    name: str = ""
    arguments: str = ""
    decoded: dict[str, Any] | None = None


@dataclass(slots=True)
class _Round:
    """The tool calls of one model answer, assembled from their deltas."""

    calls: dict[int, _PartialCall] = field(default_factory=dict)

    def add_calls(self, deltas: object) -> None:
        """Merge ``tool_calls`` deltas (streamed pieces or complete calls)."""
        if not isinstance(deltas, list):
            return
        for delta in deltas:
            if not isinstance(delta, dict):
                continue
            function = delta.get("function")
            if not isinstance(function, dict):
                function = {}
            call = self.calls.setdefault(self._key(delta, function), _PartialCall())
            if delta.get("id"):
                call.id = str(delta["id"])
            name = function.get("name")
            if isinstance(name, str) and name:
                # first piece, or a server that repeats the full name in every delta
                call.name = name if name.startswith(call.name) else call.name + name
            arguments = function.get("arguments")
            if isinstance(arguments, str):
                call.arguments += arguments
            elif isinstance(arguments, dict):
                call.decoded = {str(k): v for k, v in arguments.items()}

    def _key(self, delta: dict[str, Any], function: dict[str, Any]) -> int:
        """Which call a delta belongs to: its ``index``; without one, by id, else a new call or the last one."""
        index = delta.get("index")
        if isinstance(index, int):
            return index
        call_id = delta.get("id")
        for key, call in self.calls.items():
            if call_id and call.id == call_id:
                return key
        if call_id or function.get("name") or not self.calls:
            return max(self.calls, default=-1) + 1
        return max(self.calls)

    def tool_calls(self, step: int) -> list[dict[str, Any]]:
        """The assembled calls in OpenAI form (missing ids filled in, arguments as a string)."""
        calls: list[dict[str, Any]] = []
        for number, key in enumerate(sorted(self.calls)):
            partial = self.calls[key]
            arguments = partial.arguments
            if partial.decoded is not None and not arguments:
                arguments = json.dumps(partial.decoded, ensure_ascii=False)
            calls.append(
                {
                    "id": partial.id or f"call_{step}_{number}",
                    "type": "function",
                    "function": {"name": partial.name.strip(), "arguments": arguments},
                }
            )
        return calls


@adapter(PORT_CHAT_MODEL, "openai_compatible")
class OpenAICompatibleChatModel:
    """Chat model behind an OpenAI-compatible HTTP API.

    Args:
        config: Endpoint (``base_url``, ``model``, optional API key).
        settings: Process settings (``[modules.llm] openai_timeout_s``, ``openai_stream``).
        clock: Unused.

    Raises:
        LLMUnavailable: If the endpoint has no base URL or no model.
    """

    def __init__(
        self, config: EndpointConfig, *, settings: Settings | None = None, clock: Clock | None = None
    ) -> None:
        del clock
        if not config.base_url:
            raise LLMUnavailable(
                Text(
                    "The endpoint has no base URL (e.g. http://ollama:11434/v1).",
                    "Der Endpunkt hat keine Basis-URL (z. B. http://ollama:11434/v1).",
                )
            )
        if not config.model:
            raise LLMUnavailable(
                Text(
                    "The endpoint names no model (e.g. qwen3:14b).",
                    "Der Endpunkt nennt kein Modell (z. B. qwen3:14b).",
                )
            )
        options = {**llm_options(settings), **config.options}
        self._base = config.base_url.rstrip("/")
        self._model = config.model
        self._key = config.api_key
        self._timeout_s = float(options.get("openai_timeout_s", DEFAULT_TIMEOUT_S))
        self._stream = _flag(options.get("openai_stream", True))

    @property
    def name(self) -> str:
        """``openai_compatible:<model>``."""
        return f"openai_compatible:{self._model}"

    async def chat(
        self, system: str, messages: Sequence[ChatMessage], tools: Sequence[ToolDef], session: ToolSession
    ) -> AsyncIterator[ChatEvent]:
        """Run the tool loop and yield the answer while it arrives."""
        conversation = _conversation(system, messages)
        offered = {tool.name: tool for tool in tools}
        functions = [function_schema(tool) for tool in tools]
        text = _VisibleText()
        stream = self._stream
        async with self._client() as client:
            for step in range(MAX_STEPS):
                answer = _Round()
                text.start_round()
                deltas = self._deltas(client, conversation, functions, answer, stream=stream)
                async with contextlib.aclosing(deltas):
                    async for raw in deltas:
                        if raw is None:  # the server refused streaming
                            stream = False
                            continue
                        for piece in text.feed(raw):
                            yield TextDelta(piece)
                for piece in text.end_round():
                    yield TextDelta(piece)
                calls = answer.tool_calls(step)
                if not calls:
                    break
                conversation.append({"role": "assistant", "content": text.round_text(), "tool_calls": calls})
                for raw_call in calls:
                    content, executed = await _run_call(raw_call, offered, session)
                    if executed is not None:
                        yield executed
                    conversation.append({"role": "tool", "tool_call_id": raw_call["id"], "content": content})
            else:
                yield TextDelta(
                    tr(
                        prompt_language(system),
                        "\n\n(Stopped: too many tool steps.)",
                        "\n\n(Abgebrochen: zu viele Werkzeugschritte.)",
                    )
                )
        yield Finished(model=self.name)

    async def answer_json(self, system: str, messages: Sequence[ChatMessage], schema: dict[str, Any]) -> str:
        """Request one completion in JSON mode and return its text."""
        body: dict[str, Any] = {
            "model": self._model,
            "messages": _conversation(f"{system}\n\n{json_instruction(schema)}", messages),
            "stream": False,
            "response_format": response_format(schema),
        }
        async with self._client() as client:
            response = await self._post(client, body)
            if response.status_code in RESPONSE_FORMAT_REJECTED:
                del body["response_format"]
                response = await self._post(client, body)
        return str(_message(response).get("content") or "")

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout_s, connect=min(10.0, self._timeout_s)), follow_redirects=False
        )

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}"} if self._key else {}

    async def _deltas(
        self,
        client: httpx.AsyncClient,
        conversation: list[dict[str, Any]],
        functions: list[dict[str, Any]],
        answer: _Round,
        *,
        stream: bool,
    ) -> AsyncGenerator[str | None]:
        """Request one completion; yield its text in pieces and collect its tool calls in ``answer``.

        Yields ``None`` once if the server refused streaming (the request was then repeated without it).
        """
        body: dict[str, Any] = {"model": self._model, "messages": conversation, "stream": stream}
        if functions:
            body["tools"] = functions
        if not stream:
            message = _message(await self._post(client, body))
            async for piece in _from_message(message, answer):
                yield piece
            return
        url = f"{self._base}/chat/completions"
        try:
            async with client.stream("POST", url, json=body, headers=self._headers()) as response:
                if response.status_code in STREAM_REJECTED:
                    await response.aread()
                    log.info("llm_stream_rejected", status=response.status_code, model=self._model)
                    refused = True
                else:
                    refused = False
                    _check_status(response)
                    if response.status_code >= 400:
                        await response.aread()
                        _message(response)  # raises with the server's error text
                    content_type = response.headers.get("content-type", "")
                    if "text/event-stream" not in content_type and "application/json" in content_type:
                        await response.aread()
                        async for piece in _from_message(_message(response), answer):
                            yield piece
                        return
                    async for piece in _events(response, answer):
                        yield piece
        except httpx.HTTPError as exc:
            raise LLMUnavailable(_unreachable(self._base, exc)) from exc
        if refused:
            yield None
            body["stream"] = False
            message = _message(await self._post(client, body))
            async for piece in _from_message(message, answer):
                yield piece

    async def _post(self, client: httpx.AsyncClient, body: dict[str, Any]) -> httpx.Response:
        """Send a completion request; raises on transport errors, limits and rejected keys."""
        try:
            response = await client.post(f"{self._base}/chat/completions", json=body, headers=self._headers())
        except httpx.HTTPError as exc:
            raise LLMUnavailable(_unreachable(self._base, exc)) from exc
        _check_status(response)
        return response


_GARBLED: Final = Text(
    "The language model sent an answer that cannot be read.",
    "Das Sprachmodell hat eine unverständliche Antwort geschickt.",
)


def _unreachable(base: str, exc: Exception) -> Text:
    name = type(exc).__name__
    return Text(
        f"Language model at {base} is not reachable ({name}).",
        f"Sprachmodell unter {base} nicht erreichbar ({name}).",
    )


def _flag(value: object) -> bool:
    """Read an on/off option (``false``/``0``/``no``/``off`` from an environment variable count as off)."""
    if isinstance(value, str):
        return value.strip().lower() not in {"false", "0", "no", "off", ""}
    return bool(value)


def _check_status(response: httpx.Response) -> None:
    """Raise on usage limits and rejected keys."""
    if response.status_code == 429:
        raise RateLimited(
            Text(
                "The language model reports too many requests.", "Das Sprachmodell meldet zu viele Anfragen."
            ),
            retry_after_s=_retry_after(response.headers),
        )
    if response.status_code in (401, 403):
        raise LLMUnavailable(
            Text("The language model rejects the API key.", "Das Sprachmodell lehnt den API-Schlüssel ab.")
        )


async def _from_message(message: dict[str, Any], answer: _Round) -> AsyncIterator[str]:
    """Take the tool calls of a complete (non-streamed) message into ``answer``; yield its text as one piece."""
    text = str(message.get("content") or "")
    answer.add_calls(message.get("tool_calls"))
    if text:
        yield text


async def _events(response: httpx.Response, answer: _Round) -> AsyncIterator[str]:
    """Read the server-sent events of a streamed completion; yield text deltas, collect tool calls.

    Raises:
        LLMUnavailable: If the stream reports an error.
    """
    async for line in response.aiter_lines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError:
            log.info("llm_stream_bad_chunk", chunk=data[:200])
            continue
        if not isinstance(chunk, dict):
            continue
        if chunk.get("error"):
            detail = _error_text(chunk["error"])
            raise LLMUnavailable(Text(f"Language model error: {detail}", f"Sprachmodell-Fehler: {detail}"))
        choices = chunk.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            continue
        delta = choices[0].get("delta") or choices[0].get("message") or {}
        if not isinstance(delta, dict):
            continue
        answer.add_calls(delta.get("tool_calls"))
        content = delta.get("content")
        if isinstance(content, str) and content:
            yield content


def _error_text(error: object) -> str:
    if isinstance(error, dict):
        return str(error.get("message") or error)[:200]
    return str(error)[:200]


def _conversation(system: str, messages: Sequence[ChatMessage]) -> list[dict[str, Any]]:
    """Return the ``messages`` of a request: the system prompt, then the history."""
    conversation: list[dict[str, Any]] = [{"role": "system", "content": system}]
    conversation += [{"role": message.role, "content": message_content(message)} for message in messages]
    return conversation


def _message(response: httpx.Response) -> dict[str, Any]:
    """Return the first choice's message of a completion response.

    Raises:
        LLMUnavailable: On an error status or an unexpected body.
    """
    if response.status_code >= 400:
        try:
            detail = _error_text(response.json().get("error") or response.text)
        except (ValueError, AttributeError):
            detail = response.text[:200]
        status = response.status_code
        raise LLMUnavailable(
            Text(f"Language model error {status}: {detail}", f"Sprachmodell-Fehler {status}: {detail}")
        )
    try:
        message = response.json()["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMUnavailable(_GARBLED) from exc
    if not isinstance(message, dict):
        raise LLMUnavailable(_GARBLED)
    return message


def _tool_error(message: str, **extra: Any) -> str:
    return json.dumps({"error": message, **extra}, ensure_ascii=False)


async def _run_call(
    raw: dict[str, Any], offered: dict[str, ToolDef], session: ToolSession
) -> tuple[str, ToolExecuted | None]:
    """Execute one assembled tool call; returns the tool message content and the event (``None`` on failure).

    Never raises for problems of the call itself: they become an ``{"error": …}`` the model can act on.
    """
    function = raw.get("function") or {}
    name = str(function.get("name") or "")
    if name not in offered:
        known = ", ".join(sorted(offered)) or "none"
        label = f"unknown tool {name!r}" if name else "the tool call has no name"
        return _tool_error(f"{label}; available tools: {known}"), None
    try:
        arguments = parse_arguments(function.get("arguments"))
    except ValueError as exc:
        log.info("llm_tool_bad_arguments", tool=name, error=str(exc))
        return _tool_error(
            f"{exc}. Call {name} again with one JSON object as arguments.",
            schema=offered[name].input_schema,
        ), None
    call = ToolCall(name=name, arguments=arguments)
    try:
        result = await session.execute(call)
    except HalewiseError as exc:
        return _tool_error(exc.detail or str(exc)), None
    except ValidationError as exc:
        return _tool_error(f"invalid arguments for {name}: {exc.errors(include_url=False)}"), None
    except Exception:
        log.exception("llm_tool_crashed", tool=name)
        return _tool_error(f"{name} failed with an internal error; do not retry it"), None
    return result.model_dump_json(), ToolExecuted(call=call, result=result)


def _retry_after(headers: httpx.Headers) -> float | None:
    value = headers.get("retry-after")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None
