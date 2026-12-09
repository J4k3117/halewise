# SPDX-License-Identifier: AGPL-3.0-only

"""``llm.ChatModel`` and ``llm.Transcriber`` adapters ``fake``: deterministic rules for the demo profile and tests (no model, no network).

Rules (on the last user message):

* a body weight ("82,4 kg", "wiege 82,4", "weigh 82.4", "Gewicht 82.4" or just "82,4") -> ``body_add_weight``,
* "<n> g <food> gegessen" / "ate <n> g <food>" -> ``nutrition_add_entry`` (if that tool is offered; arguments are
  matched to its schema),
* anything else -> a short, friendly answer.

Answers are German if the system prompt is the German coach prompt ("Antworte auf Deutsch"), else English.

Tools run through :attr:`~halewise.modules.llm.ports.ToolSession.execute`, like an open model would run them.

Structured answers (:meth:`FakeChatModel.answer_json`): a scripted reply (``data`` or raw ``text``), else a minimal
object built from the schema (:func:`sample_value`: defaults, first enum value, minimums, empty strings) so the
``demo`` profile gets a valid answer.

Tests can script the next answers with :func:`scripted` (text, tool calls, JSON data, a rate limit or a failure).

Speech recognition (:class:`FakeTranscriber`) returns :data:`FAKE_TRANSCRIPT` (a weight the chat rules understand,
so a voice message in the ``demo`` profile ends up in the weight list); tests script other results with
:func:`scripted_transcripts`.
"""

import contextlib
import json
import re
from collections import deque
from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from halewise.contracts.tools import ToolCall
from halewise.core.clock import Clock
from halewise.core.config import Settings
from halewise.core.errors import HalewiseError
from halewise.core.i18n import Language, Text, tr
from halewise.core.registry import adapter
from halewise.modules.llm.ports import (
    PORT_CHAT_MODEL,
    PORT_TRANSCRIBER,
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

_NUMBER: Final = r"(\d{2,3}(?:[.,]\d{1,2})?)"
_WEIGHT_PATTERNS: Final = (
    re.compile(rf"{_NUMBER}\s*(?:kg|kilo)\b", re.IGNORECASE),
    re.compile(rf"(?:wiege|gewicht|waage|weigh|weight|scale)\D{{0,20}}?{_NUMBER}", re.IGNORECASE),
    re.compile(rf"^\s*{_NUMBER}\s*$"),
)
_FOOD_PATTERNS: Final = (
    re.compile(
        r"(\d+(?:[.,]\d+)?)\s*(?:g|gramm)\s+(.+?)\s+(?:gegessen|getrunken|gefrühstückt)", re.IGNORECASE
    ),
    re.compile(
        r"(?:ate|had|drank|eaten)\s+(\d+(?:[.,]\d+)?)\s*(?:g|grams?)\s+(?:of\s+)?(.+?)[.!]?$", re.IGNORECASE
    ),
)
_AMOUNT_KEYS: Final = ("grams", "amount_g", "quantity_g", "amount", "quantity", "grams_eaten")
_FOOD_KEYS: Final = ("food", "food_name", "name", "query", "text", "description")

FAKE_TRANSCRIPT: Final = "Ich wiege heute 82,4 kg."
"""What the fake speech recognition hears in every German recording."""

FAKE_TRANSCRIPT_EN: Final = "I weigh 82.4 kg today."
"""What the fake speech recognition hears in every recording of another language."""

GREETING: Final = Text(
    'Hi! I am Halewise, your trainer. Write me for example "82.4 kg" or "ate 200 g skyr" – I will log it for you.',
    "Hallo! Ich bin Halewise, dein Trainer. Schreib mir zum Beispiel „82,4 kg“ oder „200 g Skyr gegessen“ – "
    "ich trage es für dich ein.",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class FakeReply:
    """A scripted answer of the fake model.

    Attributes:
        text: Answer text (after the tool calls); for :meth:`FakeChatModel.answer_json` the raw answer.
        tool_calls: Tools to run first (in order).
        data: Answer of :meth:`FakeChatModel.answer_json` (sent as JSON; wins over ``text``).
        rate_limit_s: Raise :class:`RateLimited` with this ``retry_after_s`` instead of answering.
        unavailable: Raise :class:`LLMUnavailable` with this message instead of answering.
    """

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    data: dict[str, Any] | None = None
    rate_limit_s: float | None = None
    unavailable: str | None = None


_script: deque[FakeReply] = deque()
"""Scripted answers, used before the rules (process-wide; tests only)."""


@contextlib.contextmanager
def scripted(*replies: FakeReply) -> Iterator[None]:
    """Let the fake give ``replies`` (one per chat call) before it falls back to its rules."""
    _script.extend(replies)
    try:
        yield
    finally:
        _script.clear()


_transcripts: deque[FakeReply] = deque()
"""Scripted speech recognition results (process-wide; tests only)."""


@contextlib.contextmanager
def scripted_transcripts(*replies: FakeReply) -> Iterator[None]:
    """Let the fake speech recognition give ``replies`` before it falls back to :data:`FAKE_TRANSCRIPT`.

    One reply per call; ``text`` is the result, ``rate_limit_s`` and ``unavailable`` raise instead.
    """
    _transcripts.extend(replies)
    try:
        yield
    finally:
        _transcripts.clear()


def parse_number(text: str) -> float:
    """Parse ``82,4`` or ``82.4``."""
    return float(text.replace(",", "."))


def find_weight(text: str) -> float | None:
    """Return a plausible body weight mentioned in ``text`` (kg), or ``None``."""
    for pattern in _WEIGHT_PATTERNS:
        match = pattern.search(text)
        if match:
            value = parse_number(match.group(1))
            if 20 < value < 400:
                return value
    return None


def food_arguments(text: str, tool: ToolDef) -> dict[str, Any] | None:
    """Build arguments for a food-logging tool from "<n> g <food> gegessen" (``None`` if nothing matches)."""
    match = next((found for pattern in _FOOD_PATTERNS if (found := pattern.search(text.strip()))), None)
    if match is None:
        return None
    properties = tool.input_schema.get("properties", {})
    amount_key = next((key for key in _AMOUNT_KEYS if key in properties), None)
    food_key = next((key for key in _FOOD_KEYS if key in properties), None)
    if amount_key is None or food_key is None:
        return None
    return {amount_key: parse_number(match.group(1)), food_key: match.group(2).strip()}


def rule_calls(text: str, tools: Sequence[ToolDef]) -> list[ToolCall]:
    """Return the tool calls the rules derive from a user message."""
    offered = {tool.name: tool for tool in tools}
    calls: list[ToolCall] = []
    food_tool = offered.get("nutrition_add_entry")
    food = food_arguments(text, food_tool) if food_tool is not None else None
    if food is not None:
        calls.append(ToolCall(name="nutrition_add_entry", arguments=food))
    elif "body_add_weight" in offered and (weight := find_weight(text)) is not None:
        calls.append(ToolCall(name="body_add_weight", arguments={"weight_kg": weight}))
    return calls


def sample_value(schema: Mapping[str, Any] | bool, root: Mapping[str, Any] | None = None) -> Any:
    """Return a minimal value that matches ``schema`` (the demo answer of :meth:`FakeChatModel.answer_json`)."""
    if not isinstance(schema, Mapping):
        return None
    root = root if root is not None else schema
    if "$ref" in schema:
        node: Any = root
        for part in str(schema["$ref"]).removeprefix("#/").split("/"):
            node = node.get(part, {}) if isinstance(node, Mapping) else {}
        return sample_value(node, root)
    if "default" in schema:
        return schema["default"]
    if "const" in schema:
        return schema["const"]
    if schema.get("enum"):
        return schema["enum"][0]
    for keyword in ("anyOf", "oneOf", "allOf"):
        if schema.get(keyword):
            return sample_value(schema[keyword][0], root)
    kind = schema.get("type", "object")
    kind = next((name for name in kind if name != "null"), "null") if isinstance(kind, list) else kind
    if kind == "object":
        properties: Mapping[str, Any] = schema.get("properties", {})
        return {key: sample_value(properties.get(key, {}), root) for key in schema.get("required", ())}
    if kind == "array":
        return [sample_value(schema.get("items", {}), root) for _ in range(int(schema.get("minItems", 0)))]
    if kind in ("number", "integer"):
        low = schema.get("minimum", schema.get("exclusiveMinimum", 0))
        value = low + 1 if "exclusiveMinimum" in schema and "minimum" not in schema else low
        return int(value) if kind == "integer" else float(value)
    if kind == "string":
        return "x" * int(schema.get("minLength", 0))
    if kind == "boolean":
        return False
    return None


def _chunks(text: str) -> Iterator[str]:
    """Split ``text`` into word-sized deltas (so the stream is exercised)."""
    yield from re.findall(r"\S+\s*|\s+", text)


@adapter(PORT_CHAT_MODEL, "fake")
class FakeChatModel:
    """Rule-based chat model.

    Args:
        config: Endpoint (only ``model`` is used, as a label).
        settings: Unused.
        clock: Unused.
    """

    def __init__(
        self,
        config: EndpointConfig | None = None,
        *,
        settings: Settings | None = None,
        clock: Clock | None = None,
    ) -> None:
        del settings, clock
        self._model = (config.model if config is not None else "") or "regeln"

    @property
    def name(self) -> str:
        """``fake:<model>``."""
        return f"fake:{self._model}"

    async def chat(
        self, system: str, messages: Sequence[ChatMessage], tools: Sequence[ToolDef], session: ToolSession
    ) -> AsyncIterator[ChatEvent]:
        """Answer with a scripted reply or the rules (in the language of the system prompt)."""
        language = prompt_language(system)
        last = next((message.content for message in reversed(messages) if message.role == "user"), "")
        if _script:
            reply = _script.popleft()
            if reply.rate_limit_s is not None:
                raise RateLimited("Fake: usage limit reached.", retry_after_s=reply.rate_limit_s)
            if reply.unavailable is not None:
                raise LLMUnavailable(reply.unavailable)
            calls, text = list(reply.tool_calls), reply.text
        else:
            calls, text = rule_calls(last, tools), ""
        summaries: list[str] = []
        failures: list[str] = []
        for call in calls:
            try:
                result = await session.execute(call)
            except HalewiseError as exc:
                failures.append(exc.detail_in(language) or str(exc))
                continue
            summaries.append(result.summary)
            yield ToolExecuted(call=call, result=result)
        if not text:
            text = _rule_text(summaries, failures, language)
        for chunk in _chunks(text):
            yield TextDelta(chunk)
        yield Finished(model=self.name)

    async def answer_json(self, system: str, messages: Sequence[ChatMessage], schema: dict[str, Any]) -> str:
        """Return a scripted reply, else a minimal object matching ``schema``."""
        del system, messages
        if _script:
            reply = _script.popleft()
            if reply.rate_limit_s is not None:
                raise RateLimited("Fake: usage limit reached.", retry_after_s=reply.rate_limit_s)
            if reply.unavailable is not None:
                raise LLMUnavailable(reply.unavailable)
            return json.dumps(reply.data) if reply.data is not None else reply.text
        return json.dumps(sample_value(schema), ensure_ascii=False)


@adapter(PORT_TRANSCRIBER, "fake")
class FakeTranscriber:
    """Speech recognition that hears :data:`FAKE_TRANSCRIPT` (or a scripted result).

    Args:
        config: Endpoint (only ``model`` is used, as a label).
        settings: Unused.
        clock: Unused.
    """

    def __init__(
        self,
        config: EndpointConfig | None = None,
        *,
        settings: Settings | None = None,
        clock: Clock | None = None,
    ) -> None:
        del settings, clock
        self._model = (config.model if config is not None else "") or "fest"

    @property
    def name(self) -> str:
        """``fake:<model>``."""
        return f"fake:{self._model}"

    async def transcribe(self, audio: bytes, mime: str, language: str = "de") -> str:
        """Return a scripted result, else :data:`FAKE_TRANSCRIPT` (German) or :data:`FAKE_TRANSCRIPT_EN`."""
        del audio, mime
        if not _transcripts:
            return FAKE_TRANSCRIPT if language.lower().startswith("de") else FAKE_TRANSCRIPT_EN
        reply = _transcripts.popleft()
        if reply.rate_limit_s is not None:
            raise RateLimited("Fake: too many requests.", retry_after_s=reply.rate_limit_s)
        if reply.unavailable is not None:
            raise LLMUnavailable(reply.unavailable)
        return reply.text


def _rule_text(summaries: Sequence[str], failures: Sequence[str], language: Language = "en") -> str:
    if failures:
        return tr(
            language, "Sorry, I could not log that: ", "Das konnte ich leider nicht eintragen: "
        ) + "; ".join(failures)
    if summaries:
        return (
            tr(language, "Done: ", "Erledigt: ")
            + "; ".join(summaries)
            + tr(language, ". Keep it up!", ". Weiter so!")
        )
    return GREETING.get(language)
