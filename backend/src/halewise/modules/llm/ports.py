# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``llm`` module: the only file other modules may import.

Ports change additively only (update the fake and the contract tests in the same commit).

The coach talks to a chat model through the :class:`LLM` facade::

    model = await scope.service(LLM).model("coach")  # resolves the configured endpoint (needs the scope)
    async for event in model.chat(system, messages, tools, session):  # needs no scope
        ...

Tools are executed *during* the chat by the adapter itself through :attr:`ToolSession.execute`. The caller learns
about every executed tool through a :class:`ToolExecuted` event.

Structured answers (e.g. estimating a meal from a photo) use :meth:`LLM.complete_json`: one answer without tools,
parsed and checked against a JSON schema::

    schema = MealEstimate.model_json_schema()  # or a hand-written JSON schema of an object
    message = ChatMessage(role="user", content="Schätze diese Mahlzeit.", images=[data_url])
    data = await scope.service(LLM).complete_json(system, [message], schema, role="fast")
    estimate = MealEstimate.model_validate(data)

Voice messages become text through :meth:`LLM.transcribe` (role ``transcribe``, a Whisper endpoint; separate from
the chat models because a speech recognition server cannot chat)::

    text = await scope.service(LLM).transcribe(audio, "audio/webm;codecs=opus", language="de")
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Final, Literal, Protocol

from pydantic import Field

from halewise.contracts.base import ContractModel
from halewise.contracts.errors import ErrorCode
from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import RateLimitedError, UnavailableError
from halewise.core.i18n import Language, Text
from halewise.core.tools import ToolSpec

PORT_CHAT_MODEL: Final = "llm.ChatModel"
"""Adapter port of the chat models; the adapter name equals the :class:`EndpointKind`."""

PORT_TRANSCRIBER: Final = "llm.Transcriber"
"""Adapter port of the speech recognition models; the adapter name equals the :class:`EndpointKind`."""

type Role = Literal["coach", "fast", "transcribe"]
"""What a model is used for: ``coach`` (the chat), ``fast`` (short helper calls; falls back to ``coach``) and
``transcribe`` (speech to text; no fallback)."""

type ChatRole = Literal["coach", "fast"]
"""The roles served by a :class:`ChatModel`."""

ROLES: Final[tuple[Role, ...]] = ("coach", "fast", "transcribe")
"""All roles."""

CHAT_ROLES: Final[tuple[ChatRole, ...]] = ("coach", "fast")
"""Roles served by a :class:`ChatModel` (the others by a :class:`Transcriber`)."""

MAX_AUDIO_BYTES: Final = 25 * 1024 * 1024
"""Largest recording :meth:`LLM.transcribe` accepts (25 MB, the limit of the OpenAI API)."""

AUDIO_TYPES: Final[dict[str, str]] = {
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/ogg": "ogg",
    "audio/opus": "ogg",
    "audio/mp4": "mp4",
    "video/mp4": "mp4",
    "audio/x-m4a": "m4a",
    "audio/m4a": "m4a",
    "audio/aac": "aac",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/flac": "flac",
}
"""Media types :meth:`LLM.transcribe` accepts (without parameters such as ``;codecs=opus``) -> file extension.
Browsers record ``audio/webm`` (Opus; Chrome, Firefox) or ``audio/mp4`` (AAC; Safari)."""


class EndpointKind(StrEnum):
    """Kind of an endpoint (= name of the ``llm.ChatModel`` or ``llm.Transcriber`` adapter that serves it)."""

    OPENAI_COMPATIBLE = "openai_compatible"
    """Ollama, vLLM or any other ``/v1/chat/completions`` server (tools as JSON-schema functions)."""
    WHISPER = "whisper"
    """Speech recognition over an OpenAI-compatible ``/v1/audio/transcriptions`` server (speaches,
    faster-whisper-server); serves only the role ``transcribe``."""
    FAKE = "fake"
    """Deterministic rules for demos and tests (chat and speech recognition)."""


CHAT_KINDS: Final = frozenset({EndpointKind.OPENAI_COMPATIBLE, EndpointKind.FAKE})
"""Endpoint kinds that can chat (roles ``coach`` and ``fast``)."""

TRANSCRIBE_KINDS: Final = frozenset({EndpointKind.WHISPER, EndpointKind.FAKE})
"""Endpoint kinds that turn speech into text (role ``transcribe``)."""


def role_kinds(role: Role) -> frozenset[EndpointKind]:
    """Return the endpoint kinds that can serve ``role``."""
    return TRANSCRIBE_KINDS if role == "transcribe" else CHAT_KINDS


GERMAN_PROMPT_MARKER: Final = "Antworte auf Deutsch"
"""Phrase of every German system prompt that expects free text (the coach prompt); adapters word their own fixed
texts (e.g. a stopped tool loop) in the prompt's language with :func:`prompt_language`."""


def prompt_language(system: str) -> Language:
    """Return the language a system prompt asks for: German if it contains :data:`GERMAN_PROMPT_MARKER`."""
    return "de" if GERMAN_PROMPT_MARKER in system else "en"


# --------------------------------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------------------------------
class RateLimited(RateLimitedError):  # noqa: N818 - port name used across modules
    """The model's usage or rate limit is reached; retry after :attr:`retry_after_s` seconds (if known)."""

    def __init__(self, detail: str | Text | None = None, *, retry_after_s: float | None = None) -> None:
        super().__init__(
            detail
            or Text(
                "The language model's usage limit is reached.",
                "Das Nutzungslimit des Sprachmodells ist erreicht.",
            ),
            retry_after_s=retry_after_s,
        )


class LLMUnavailable(UnavailableError):  # noqa: N818 - port name used across modules
    """No usable chat model (not configured, endpoint down, login failed)."""

    code = ErrorCode.LLM_UNAVAILABLE
    title = "LLM unavailable"


class LLMInvalidOutput(LLMUnavailable):
    """The model gave no JSON matching the requested schema, even on the second try.

    Attributes:
        errors: What was wrong with the last answer (``"$.kcal: expected number"``).
    """

    def __init__(self, detail: str | Text | None = None, *, errors: Sequence[str] = ()) -> None:
        super().__init__(
            detail
            or Text(
                "The language model gave no valid structured answer.",
                "Das Sprachmodell hat keine gültige strukturierte Antwort geliefert.",
            )
        )
        self.errors = tuple(errors)


# --------------------------------------------------------------------------------------------------
# Chat
# --------------------------------------------------------------------------------------------------
class ChatMessage(ContractModel):
    """One message of the conversation history (the system prompt is passed separately)."""

    role: Literal["user", "assistant"]
    content: str
    images: list[str] = Field(default_factory=list)
    """Photos as data URLs (``data:image/jpeg;base64,…``), sent along with this message (only the current turn
    has them; adapters without image support ignore them)."""


class ToolDef(ContractModel):
    """A tool offered to the model (built from a :class:`~halewise.core.tools.ToolSpec`)."""

    name: str
    description: str
    input_schema: dict[str, Any]
    """JSON schema of the arguments."""
    mutates: bool = False

    @classmethod
    def from_spec(cls, spec: ToolSpec) -> "ToolDef":
        """Describe a registered tool."""
        return cls(
            name=spec.name,
            description=spec.description,
            input_schema=spec.json_schema(),
            mutates=spec.mutates,
        )


type ToolExecutor = Callable[[ToolCall], Awaitable[ToolResult]]
"""Runs a tool call (in its own unit of work) and returns its result; raises ``HalewiseError`` on failure."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolSession:
    """How the model may run tools during one chat call (provided by the caller).

    Attributes:
        execute: Runs a tool the model asked for (in its own unit of work).
    """

    execute: ToolExecutor


@dataclass(frozen=True, slots=True)
class TextDelta:
    """A piece of the answer text (Markdown)."""

    text: str


@dataclass(frozen=True, slots=True)
class ToolExecuted:
    """The model called a tool and it was executed successfully."""

    call: ToolCall
    result: ToolResult


@dataclass(frozen=True, slots=True)
class Finished:
    """The answer is complete."""

    model: str
    """Model that answered, ``<kind>:<model>`` (e.g. ``openai_compatible:qwen3:14b``)."""


type ChatEvent = TextDelta | ToolExecuted | Finished
"""Events of :meth:`ChatModel.chat`, ending with exactly one :class:`Finished`."""


class ChatModel(Protocol):
    """Port ``llm.ChatModel``: one configured chat model with tool calling.

    Adapters are built with ``factory(config: EndpointConfig, *, settings: Settings, clock: Clock)``.
    """

    @property
    def name(self) -> str:
        """``<kind>:<model>``, e.g. ``openai_compatible:qwen3:14b``."""
        ...

    def chat(
        self, system: str, messages: Sequence[ChatMessage], tools: Sequence[ToolDef], session: ToolSession
    ) -> AsyncIterator[ChatEvent]:
        """Answer the last user message, running tools as the model decides.

        Args:
            system: System prompt.
            messages: History, oldest first; the last one is the user's new message.
            tools: Tools the model may use (empty: none).
            session: How tools are executed.

        Yields:
            Text deltas and executed tools in order, then :class:`Finished`.

        Raises:
            RateLimited: If the usage limit is reached.
            LLMUnavailable: If the model cannot be reached or fails.
        """
        ...

    async def answer_json(self, system: str, messages: Sequence[ChatMessage], schema: dict[str, Any]) -> str:
        """Answer the last user message once, without tools, asking for one JSON object matching ``schema``.

        The adapter adds the schema to the system prompt and uses the model's native JSON mode where it has one.
        Parsing and checking the answer is the caller's job (:meth:`LLM.complete_json`).

        Args:
            system: System prompt (without the schema).
            messages: History, oldest first; the last one is the user's message (may carry ``images``).
            schema: JSON schema of the expected object.

        Returns:
            The raw answer, expected to be (or contain) the JSON object.

        Raises:
            RateLimited: If the usage limit is reached.
            LLMUnavailable: If the model cannot be reached or fails.
        """
        ...


# --------------------------------------------------------------------------------------------------
# Speech recognition
# --------------------------------------------------------------------------------------------------
class Transcriber(Protocol):
    """Port ``llm.Transcriber``: one configured speech recognition model.

    Adapters are built with ``factory(config: EndpointConfig, *, settings: Settings, clock: Clock)``.
    """

    @property
    def name(self) -> str:
        """``<kind>:<model>``, e.g. ``whisper:Systran/faster-whisper-small``."""
        ...

    async def transcribe(self, audio: bytes, mime: str, language: str = "de") -> str:
        """Turn a recording into text.

        Args:
            audio: The recording (checked by the caller: not empty, at most :data:`MAX_AUDIO_BYTES`).
            mime: Its media type without parameters, a key of :data:`AUDIO_TYPES` (e.g. ``audio/webm``).
            language: ISO 639-1 code of the spoken language.

        Returns:
            The recognized text, stripped (empty if nothing was understood).

        Raises:
            RateLimited: If the server reports too many requests.
            LLMUnavailable: If the server cannot be reached or fails.
        """
        ...


# --------------------------------------------------------------------------------------------------
# Endpoint configuration
# --------------------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True, kw_only=True)
class EndpointConfig:
    """Resolved configuration an adapter is built with (secrets decrypted).

    Attributes:
        endpoint_id: ID of the stored endpoint (``"default"`` for the built-in default).
        kind: Adapter kind.
        model: Model name (``qwen3:14b`` for Ollama, ``Systran/faster-whisper-small`` for
            Whisper; empty: the adapter's default).
        base_url: Base URL of OpenAI-compatible servers (``http://ollama:11434/v1``, ``http://whisper:8000/v1``).
        api_key: Decrypted API key (``None``: not set).
        options: Extra options (from ``[modules.llm.<kind>]`` in ``halewise.toml``).
    """

    endpoint_id: str
    kind: EndpointKind
    model: str = ""
    base_url: str | None = None
    api_key: str | None = None
    options: dict[str, Any] = field(default_factory=dict)


class EndpointIn(ContractModel):
    """A new endpoint (chat or speech recognition)."""

    name: str = Field(min_length=1, max_length=100)
    """Display name, e.g. "Ollama im Heimnetz"."""
    kind: EndpointKind
    model: str = Field(default="", max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=4000)
    """API key (only for servers that need one); stored encrypted, never returned."""


class EndpointPatch(ContractModel):
    """Changes to an endpoint (omitted fields stay; ``apiKey: ""`` removes the key)."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=4000)


class Endpoint(ContractModel):
    """A stored endpoint (without its secret)."""

    id: str
    name: str
    kind: EndpointKind
    model: str
    base_url: str | None = None
    has_api_key: bool
    created_at: datetime


class RoleBinding(ContractModel):
    """Which endpoint serves a role (``endpointId: null``: the default)."""

    role: Role
    endpoint_id: str | None = None


class RoleBindingIn(ContractModel):
    """New endpoint of a role (``null``: back to the default)."""

    endpoint_id: str | None = None


class ModelStatus(ContractModel):
    """Whether a role has a usable model right now."""

    role: Role
    available: bool
    model: str | None = None
    """``<kind>:<model>`` of the model that would answer."""
    detail: str | None = None
    """German explanation when unavailable."""


class ConnectionTest(ContractModel):
    """Result of a tiny test request to an endpoint (see :meth:`LLM.test_endpoint`)."""

    ok: bool
    model: str | None = None
    """``<kind>:<model>`` of the tested model."""
    latency_ms: int | None = None
    """Time until the first answer (includes loading the model on a cold server)."""
    reply: str | None = None
    """Start of the answer (chat) or the transcript of a short silence (speech recognition)."""
    detail: str | None = None
    """Why the test failed (unreachable, key rejected, model unknown …)."""


class LLM(Protocol):
    """Facade the coach uses to talk to the configured models, plus the endpoint configuration."""

    async def model(self, role: ChatRole = "coach") -> ChatModel:
        """Return the chat model of ``role`` (the stored binding, else the default).

        Raises:
            LLMUnavailable: If no model is usable.
        """
        ...

    async def transcriber(self) -> Transcriber:
        """Return the speech recognition model of the role ``transcribe`` (the stored binding, else the default).

        Raises:
            LLMUnavailable: If speech recognition is not set up.
        """
        ...

    async def transcribe(self, audio: bytes, mime: str, language: str = "de") -> str:
        """Turn a voice message into text with the model of the role ``transcribe``.

        Args:
            audio: The recording (at most :data:`MAX_AUDIO_BYTES`).
            mime: Its media type, parameters allowed (``audio/webm;codecs=opus``, ``audio/mp4``); see
                :data:`AUDIO_TYPES`.
            language: ISO 639-1 code of the spoken language.

        Returns:
            The recognized text (empty if nothing was understood).

        Raises:
            ValidationFailedError: If the recording is empty, too large or of an unsupported type.
            RateLimited: If the server reports too many requests.
            LLMUnavailable: If speech recognition is not set up or fails.
        """
        ...

    def chat(
        self,
        system: str,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDef],
        session: ToolSession,
        *,
        role: ChatRole = "coach",
    ) -> AsyncIterator[ChatEvent]:
        """Shortcut for ``(await model(role)).chat(...)``; the scope must stay open while iterating."""
        ...

    async def complete_json(
        self,
        system: str,
        messages: Sequence[ChatMessage],
        schema: dict[str, Any],
        *,
        role: ChatRole = "coach",
    ) -> dict[str, Any]:
        """Ask the model of ``role`` for one JSON object matching ``schema`` (no tools, photos allowed).

        The answer is parsed (also from a code fence or surrounding text) and checked against the schema. If it is
        invalid, the model is asked exactly once more, told what was wrong; then :class:`LLMInvalidOutput`.

        Args:
            system: System prompt describing the task (the schema is added by the adapter).
            messages: History, oldest first; the last user message may carry ``images`` (data URLs).
            schema: JSON schema of an object, e.g. ``Model.model_json_schema()`` (subset: types, properties,
                required, items, enum, bounds, anyOf/oneOf/allOf, local ``$ref``).
            role: Which model answers (``fast`` falls back to ``coach``).

        Returns:
            The validated object.

        Raises:
            LLMInvalidOutput: If the second answer is still no valid JSON for the schema.
            RateLimited: If the usage limit is reached.
            LLMUnavailable: If no model is usable or it fails.
        """
        ...

    async def status(self, role: Role = "coach") -> ModelStatus:
        """Report whether ``role`` has a usable model (``transcribe``: whether speech recognition works)."""
        ...

    async def list_endpoints(self) -> list[Endpoint]:
        """Return all stored endpoints, oldest first."""
        ...

    async def test_endpoint(self, endpoint_id: str) -> ConnectionTest:
        """Send a tiny request to a stored endpoint and report whether it answers.

        Chat endpoints get a one-word prompt (the test ends with the first text); speech recognition gets half a
        second of silence. Failures are reported in the result, not raised.

        Raises:
            NotFoundError: If the endpoint does not exist.
        """
        ...

    async def create_endpoint(self, data: EndpointIn) -> Endpoint:
        """Store an endpoint (the API key encrypted).

        Raises:
            UnavailableError: If an API key is given but no ``secret_key`` is configured.
        """
        ...

    async def update_endpoint(self, endpoint_id: str, data: EndpointPatch) -> Endpoint:
        """Change an endpoint.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def delete_endpoint(self, endpoint_id: str) -> None:
        """Delete an endpoint; roles bound to it fall back to the default.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def list_roles(self) -> list[RoleBinding]:
        """Return the binding of every role."""
        ...

    async def set_role(self, role: Role, data: RoleBindingIn) -> RoleBinding:
        """Bind ``role`` to an endpoint (or back to the default).

        Raises:
            NotFoundError: If the endpoint does not exist.
            ValidationFailedError: If the endpoint's kind cannot serve ``role`` (see :func:`role_kinds`).
        """
        ...
