# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.llm.ports.LLM`: endpoint storage and model resolution.

Which model answers a role:

1. the endpoint bound to the role in ``llm_roles`` (``fast`` falls back to the binding of ``coach``),
2. else the default: ``[adapters] "llm.ChatModel"`` if set; in the ``demo``/``cloud`` profiles the fake; else an
   OpenAI-compatible server if ``[modules.llm] openai_base_url`` is set (e.g. Ollama at ``http://ollama:11434/v1``
   with ``openai_model``); else no model (:class:`LLMUnavailable` with a German explanation).

Which model transcribes (role ``transcribe``, no fallback to ``coach``):

1. the endpoint bound to ``transcribe`` (kind ``whisper`` or ``fake``),
2. else the default: ``[adapters] "llm.Transcriber"`` if set; in the ``demo``/``cloud`` profiles the fake; else
   Whisper if ``[modules.llm] whisper_base_url`` is set; else none (:class:`LLMUnavailable`).

Structured answers (:meth:`LLMServiceImpl.complete_json`): the adapter's raw answer is parsed with
:func:`~halewise.modules.llm.schema.extract_json` and checked with :func:`~halewise.modules.llm.schema.validate`.
An invalid answer gets exactly one retry with the same messages (so photos stay attached) and the errors appended to
the system prompt; a second invalid answer raises :class:`LLMInvalidOutput`.

Connection test (:meth:`LLMServiceImpl.test_endpoint`, "Test connection" in the settings): chat endpoints get a
one-word prompt and the test ends with the first text; Whisper gets half a second of silence. The result reports
``ok``, the latency and the error text instead of raising. The test waits as long as a real request would
(:func:`connection_timeout_s`), since a cold server on slow hardware or a thinking model may need minutes.
"""

import asyncio
import io
import time
import wave
from collections.abc import AsyncIterator, Sequence
from typing import Any, Final

import httpx
import structlog
from sqlalchemy import delete, select

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.config import Settings
from halewise.core.crypto import decrypt_secret, encrypt_secret
from halewise.core.errors import HalewiseError, NotFoundError, ValidationFailedError
from halewise.core.i18n import Text
from halewise.core.registry import AdapterNotFoundError
from halewise.core.runtime import Scope
from halewise.modules.llm.adapters import openai_compatible, whisper
from halewise.modules.llm.adapters.common import base_mime, llm_options
from halewise.modules.llm.models import LlmEndpoint, LlmRole
from halewise.modules.llm.ports import (
    AUDIO_TYPES,
    CHAT_ROLES,
    MAX_AUDIO_BYTES,
    PORT_CHAT_MODEL,
    PORT_TRANSCRIBER,
    ROLES,
    ChatEvent,
    ChatMessage,
    ChatModel,
    ChatRole,
    ConnectionTest,
    Endpoint,
    EndpointConfig,
    EndpointIn,
    EndpointKind,
    EndpointPatch,
    LLMInvalidOutput,
    LLMUnavailable,
    ModelStatus,
    Role,
    RoleBinding,
    RoleBindingIn,
    TextDelta,
    ToolDef,
    ToolSession,
    Transcriber,
    role_kinds,
)
from halewise.modules.llm.schema import extract_json, validate

log = structlog.get_logger(__name__)

TEST_SYSTEM: Final = "This is a connection test. Answer with one short word."
TEST_PROMPT: Final = "Ping"
TEST_REPLY_CHARS: Final = 80

JSON_ATTEMPTS: Final = 2
"""Model calls per :meth:`LLMServiceImpl.complete_json`: the first answer plus one retry."""

NO_MODEL_MESSAGE: Final = Text(
    "No language model set up: under Settings → AI models add an OpenAI-compatible endpoint (e.g. Ollama, "
    "base URL http://ollama:11434/v1) and assign it to the role Coach. Alternatively set "
    "HALEWISE_MODULES__LLM__OPENAI_BASE_URL and HALEWISE_MODULES__LLM__OPENAI_MODEL in .env "
    "([modules.llm] openai_base_url and openai_model in halewise.toml).",
    "Kein Sprachmodell eingerichtet: unter Einstellungen → KI-Modelle einen OpenAI-kompatiblen Endpunkt "
    "(z. B. Ollama, Basis-URL http://ollama:11434/v1) anlegen und der Rolle Trainer zuordnen. Alternativ "
    "HALEWISE_MODULES__LLM__OPENAI_BASE_URL und HALEWISE_MODULES__LLM__OPENAI_MODEL in .env setzen "
    "([modules.llm] openai_base_url und openai_model in halewise.toml).",
)

NO_TRANSCRIBER_MESSAGE: Final = Text(
    "No speech recognition set up: add a Whisper endpoint (kind whisper, base URL e.g. "
    "http://whisper:8000/v1) and assign it to the role transcribe, or set [modules.llm] whisper_base_url in "
    "halewise.toml.",
    "Keine Spracherkennung eingerichtet: einen Whisper-Endpunkt (Art whisper, Basis-URL z. B. "
    "http://whisper:8000/v1) anlegen und der Rolle transcribe zuordnen oder [modules.llm] whisper_base_url in "
    "halewise.toml setzen.",
)


def connection_timeout_s(settings: Settings | None, kind: EndpointKind) -> float:
    """Return the longest wait of the connection test for an endpoint of ``kind``.

    ``[modules.llm] test_timeout_s`` if set; else the request timeout of the adapter (``whisper_timeout_s`` for
    Whisper, ``openai_timeout_s`` otherwise), so the test gives up no earlier than a real request.

    Args:
        settings: Process settings (``None``: defaults only).
        kind: Kind of the tested endpoint.

    Returns:
        The timeout in seconds.
    """
    options = llm_options(settings)
    if "test_timeout_s" in options:
        return float(options["test_timeout_s"])
    if kind is EndpointKind.WHISPER:
        return float(options.get("whisper_timeout_s", whisper.DEFAULT_TIMEOUT_S))
    return float(options.get("openai_timeout_s", openai_compatible.DEFAULT_TIMEOUT_S))


def _timeout_detail(waited_s: float) -> Text:
    """Explain a connection test without an answer in time (slow hardware or a thinking model)."""
    return Text(
        f"No answer within {waited_s:.0f} seconds. Slow hardware (CPU only) or a thinking model may need longer; "
        "the chat may still work.",
        f"Keine Antwort innerhalb von {waited_s:.0f} Sekunden. Langsame Hardware (nur CPU) oder ein Denkmodell "
        "brauchen eventuell länger; der Chat kann trotzdem funktionieren.",
    )


def _selected(settings: Settings, port: str) -> str | None:
    """Return the adapter chosen for ``port`` in ``[adapters]`` (the first of a list), or ``None``."""
    selection = settings.adapters.get(port)
    return selection if isinstance(selection, str) else (selection[0] if selection else None)


def default_config(settings: Settings) -> EndpointConfig:
    """Return the built-in default endpoint (see the module docstring).

    Raises:
        LLMUnavailable: If no default model is usable.
    """
    options = llm_options(settings)
    chosen = _selected(settings, PORT_CHAT_MODEL)
    if chosen is None:
        if settings.uses_fakes:
            chosen = EndpointKind.FAKE.value
        elif options.get("openai_base_url"):
            chosen = EndpointKind.OPENAI_COMPATIBLE.value
        else:
            raise LLMUnavailable(NO_MODEL_MESSAGE)
    try:
        kind = EndpointKind(chosen)
    except ValueError as exc:
        raise LLMUnavailable(
            Text(
                f"Unknown language model adapter {chosen!r} in [adapters].",
                f"Unbekannter Sprachmodell-Adapter {chosen!r} in [adapters].",
            )
        ) from exc
    if kind is EndpointKind.OPENAI_COMPATIBLE:
        api_key = options.get("openai_api_key")
        return EndpointConfig(
            endpoint_id="default",
            kind=kind,
            model=str(options.get("openai_model") or ""),
            base_url=str(options.get("openai_base_url") or "") or None,
            api_key=str(api_key) if api_key else None,
        )
    return EndpointConfig(endpoint_id="default", kind=kind)


def default_transcribe_config(settings: Settings) -> EndpointConfig:
    """Return the built-in default speech recognition (see the module docstring).

    Raises:
        LLMUnavailable: If speech recognition is not set up.
    """
    options = llm_options(settings)
    chosen = _selected(settings, PORT_TRANSCRIBER)
    if chosen is None:
        if settings.uses_fakes:
            chosen = EndpointKind.FAKE.value
        elif options.get("whisper_base_url"):
            chosen = EndpointKind.WHISPER.value
        else:
            raise LLMUnavailable(NO_TRANSCRIBER_MESSAGE)
    try:
        kind = EndpointKind(chosen)
    except ValueError as exc:
        raise LLMUnavailable(
            Text(
                f"Unknown speech recognition adapter {chosen!r} in [adapters].",
                f"Unbekannter Spracherkennungs-Adapter {chosen!r} in [adapters].",
            )
        ) from exc
    if kind is EndpointKind.WHISPER:
        api_key = options.get("whisper_api_key")
        return EndpointConfig(
            endpoint_id="default",
            kind=kind,
            model=str(options.get("whisper_model") or ""),
            base_url=str(options.get("whisper_base_url") or "") or None,
            api_key=str(api_key) if api_key else None,
        )
    return EndpointConfig(endpoint_id="default", kind=kind)


def _build(scope: Scope, port: str, config: EndpointConfig, label: Text) -> Any:
    """Build the adapter of ``port`` that serves ``config``.

    Raises:
        LLMUnavailable: If the adapter is unknown, unavailable or rejects the configuration.
    """
    try:
        entry = scope.adapters.get(port, config.kind.value)
    except AdapterNotFoundError as exc:
        kind = config.kind.value
        raise LLMUnavailable(
            Text(
                f"{label.en} adapter {kind!r} is not installed.",
                f"{label.de}-Adapter {kind!r} ist nicht installiert.",
            )
        ) from exc
    if not entry.available:
        kind, missing = config.kind.value, ", ".join(entry.missing)
        raise LLMUnavailable(
            Text(
                f"{label.en} adapter {kind!r} needs: {missing}.",
                f"{label.de}-Adapter {kind!r} braucht: {missing}.",
            )
        )
    return entry.factory(config, settings=scope.settings, clock=scope.clock)


def build_model(scope: Scope, config: EndpointConfig) -> ChatModel:
    """Build the chat adapter that serves ``config``.

    Raises:
        LLMUnavailable: If the adapter is unknown, unavailable or rejects the configuration.
    """
    model: ChatModel = _build(scope, PORT_CHAT_MODEL, config, Text("Language model", "Sprachmodell"))
    return model


def build_transcriber(scope: Scope, config: EndpointConfig) -> Transcriber:
    """Build the speech recognition adapter that serves ``config``.

    Raises:
        LLMUnavailable: If the adapter is unknown, unavailable or rejects the configuration.
    """
    transcriber: Transcriber = _build(
        scope, PORT_TRANSCRIBER, config, Text("Speech recognition", "Spracherkennungs")
    )
    return transcriber


def check_audio(audio: bytes, mime: str) -> str:
    """Check a recording for :meth:`LLMServiceImpl.transcribe`; returns its media type without parameters.

    Raises:
        ValidationFailedError: If it is empty, too large or of an unsupported type.
    """
    media_type = base_mime(mime)
    if media_type not in AUDIO_TYPES:
        raise ValidationFailedError(
            Text(
                f"This audio format ({media_type or 'unknown'}) is not supported (e.g. audio/webm, audio/mp4).",
                f"Dieses Audioformat ({media_type or 'unbekannt'}) wird nicht unterstützt (z. B. audio/webm, audio/mp4).",
            )
        )
    if not audio:
        raise ValidationFailedError(Text("The recording is empty.", "Die Aufnahme ist leer."))
    if len(audio) > MAX_AUDIO_BYTES:
        limit = MAX_AUDIO_BYTES // (1024 * 1024)
        raise ValidationFailedError(
            Text(
                f"The recording is too large (at most {limit} MB).",
                f"Die Aufnahme ist zu groß (höchstens {limit} MB).",
            )
        )
    return media_type


def check_json_answer(text: str, schema: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Parse a raw model answer and check it against ``schema``.

    Returns:
        The object and no errors, or ``None`` and what is wrong.
    """
    try:
        value = extract_json(text)
    except ValueError:
        return None, ["the answer contains no JSON"]
    if not isinstance(value, dict):
        return None, ["$: expected a JSON object"]
    errors = validate(value, schema)
    return (None, errors) if errors else (value, [])


def retry_system(system: str, errors: Sequence[str]) -> str:
    """Return the system prompt of the retry: the original plus what was wrong with the first answer."""
    return (
        f"{system}\n\nYour previous answer was rejected: {'; '.join(errors)}. "
        "Answer again with only the corrected JSON object."
    )


def silent_wav(seconds: float = 0.5, rate: int = 16_000) -> bytes:
    """Return a WAV recording of silence (16-bit mono), the test input for speech recognition."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(rate)
        recording.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()


async def _no_tools(call: ToolCall) -> ToolResult:
    raise ValidationFailedError(f"No tools during a connection test ({call.name}).")


async def probe_chat(model: ChatModel) -> str:
    """Send the test prompt; return the first text of the answer (the stream is closed right after it)."""
    events = model.chat(
        TEST_SYSTEM, [ChatMessage(role="user", content=TEST_PROMPT)], [], ToolSession(execute=_no_tools)
    )
    try:
        async for event in events:
            if isinstance(event, TextDelta) and event.text.strip():
                return event.text.strip()
        return ""
    finally:
        aclose = getattr(events, "aclose", None)
        if aclose is not None:
            await aclose()


def _to_dto(row: LlmEndpoint) -> Endpoint:
    return Endpoint(
        id=row.id,
        name=row.name,
        kind=EndpointKind(row.kind),
        model=row.model,
        base_url=row.base_url,
        has_api_key=row.api_key_enc is not None,
        created_at=row.created_at,
    )


def _check_endpoint(kind: EndpointKind, base_url: str | None, model: str) -> None:
    if kind is EndpointKind.OPENAI_COMPATIBLE and (not base_url or not model):
        raise ValidationFailedError(
            Text(
                "An OpenAI-compatible endpoint needs a base URL and a model.",
                "Ein OpenAI-kompatibler Endpunkt braucht Basis-URL und Modell.",
            )
        )
    if kind is EndpointKind.WHISPER and not base_url:
        raise ValidationFailedError(
            Text(
                "A Whisper endpoint needs a base URL (e.g. http://whisper:8000/v1).",
                "Ein Whisper-Endpunkt braucht eine Basis-URL (z. B. http://whisper:8000/v1).",
            )
        )


class LLMServiceImpl:
    """Endpoints in ``llm_endpoints``/``llm_roles``, the chat facade and speech recognition."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    # Chat ------------------------------------------------------------------------------------------
    async def model(self, role: ChatRole = "coach") -> ChatModel:
        """Return the chat model of ``role``."""
        if role not in CHAT_ROLES:
            raise LLMUnavailable(
                Text(f"The role {role!r} is no chat model.", f"Die Rolle {role!r} ist kein Chat-Modell.")
            )
        return build_model(self._scope, await self._config(role))

    async def chat(
        self,
        system: str,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDef],
        session: ToolSession,
        *,
        role: ChatRole = "coach",
    ) -> AsyncIterator[ChatEvent]:
        """Chat with the model of ``role``."""
        model = await self.model(role)
        async for event in model.chat(system, messages, tools, session):
            yield event

    async def complete_json(
        self,
        system: str,
        messages: Sequence[ChatMessage],
        schema: dict[str, Any],
        *,
        role: ChatRole = "coach",
    ) -> dict[str, Any]:
        """Ask the model of ``role`` for a JSON object matching ``schema`` (one retry on an invalid answer)."""
        model = await self.model(role)
        prompt = system
        errors: list[str] = []
        for attempt in range(1, JSON_ATTEMPTS + 1):
            text = await model.answer_json(prompt, messages, schema)
            value, errors = check_json_answer(text, schema)
            if value is not None:
                return value
            log.info("llm_invalid_json", model=model.name, attempt=attempt, errors=errors)
            prompt = retry_system(system, errors)
        raise LLMInvalidOutput(
            Text(
                f"The language model gave no valid structured answer ({errors[0]}).",
                f"Das Sprachmodell hat keine gültige strukturierte Antwort geliefert ({errors[0]}).",
            ),
            errors=errors,
        )

    # Speech recognition ----------------------------------------------------------------------------
    async def transcriber(self) -> Transcriber:
        """Return the speech recognition model of the role ``transcribe``."""
        return build_transcriber(self._scope, await self._config("transcribe"))

    async def transcribe(self, audio: bytes, mime: str, language: str = "de") -> str:
        """Check the recording and turn it into text."""
        media_type = check_audio(audio, mime)
        transcriber = await self.transcriber()
        text = await transcriber.transcribe(audio, media_type, language)
        log.info(
            "llm_transcribed", model=transcriber.name, bytes=len(audio), mime=media_type, chars=len(text)
        )
        return text

    # Status ----------------------------------------------------------------------------------------
    async def status(self, role: Role = "coach") -> ModelStatus:
        """Report whether ``role`` has a usable model."""
        try:
            name = (await self.transcriber()).name if role == "transcribe" else (await self.model(role)).name
        except LLMUnavailable as exc:
            return ModelStatus(role=role, available=False, detail=exc.detail_in(await self._scope.language()))
        return ModelStatus(role=role, available=True, model=name)

    async def _config(self, role: Role) -> EndpointConfig:
        candidates: tuple[str, ...] = (role, "coach") if role == "fast" else (role,)
        for candidate in candidates:
            binding = await self._scope.session.get(LlmRole, candidate)
            if binding is None:
                continue
            endpoint = await self._scope.session.get(LlmEndpoint, binding.endpoint_id)
            if endpoint is not None:
                if EndpointKind(endpoint.kind) not in role_kinds(role):
                    label = f"{endpoint.name!r} ({endpoint.kind})"
                    raise LLMUnavailable(
                        Text(
                            f"The endpoint {label} does not fit the role {role!r}.",
                            f"Der Endpunkt {label} passt nicht zur Rolle {role!r}.",
                        )
                    )
                return self._endpoint_config(endpoint)
        if role == "transcribe":
            return default_transcribe_config(self._scope.settings)
        return default_config(self._scope.settings)

    def _endpoint_config(self, row: LlmEndpoint) -> EndpointConfig:
        api_key = decrypt_secret(self._scope.settings, row.api_key_enc) if row.api_key_enc else None
        return EndpointConfig(
            endpoint_id=row.id,
            kind=EndpointKind(row.kind),
            model=row.model,
            base_url=row.base_url,
            api_key=api_key,
        )

    # Endpoints -------------------------------------------------------------------------------------
    async def test_endpoint(self, endpoint_id: str) -> ConnectionTest:
        """Send a tiny request to the endpoint; failures end up in the result."""
        config = self._endpoint_config(await self._get(endpoint_id))
        timeout_s = connection_timeout_s(self._scope.settings, config.kind)
        name: str | None = None
        started = time.perf_counter()
        try:
            async with asyncio.timeout(timeout_s):
                if config.kind is EndpointKind.WHISPER:
                    transcriber = build_transcriber(self._scope, config)
                    name = transcriber.name
                    reply = await transcriber.transcribe(silent_wav(), "audio/wav", "en")
                else:
                    model = build_model(self._scope, config)
                    name = model.name
                    reply = await probe_chat(model)
        except TimeoutError:
            detail = _timeout_detail(timeout_s).get(await self._scope.language())
            return ConnectionTest(ok=False, model=name, detail=detail)
        except HalewiseError as exc:
            language = await self._scope.language()
            if isinstance(exc.__cause__, httpx.ReadTimeout):  # the adapter's own read timeout came first
                waited_s = time.perf_counter() - started
                return ConnectionTest(ok=False, model=name, detail=_timeout_detail(waited_s).get(language))
            detail = exc.detail_in(language) or str(exc)
            return ConnectionTest(ok=False, model=name, detail=detail)
        latency_ms = round((time.perf_counter() - started) * 1000)
        log.info("llm_endpoint_tested", model=name, latency_ms=latency_ms)
        return ConnectionTest(ok=True, model=name, latency_ms=latency_ms, reply=reply[:TEST_REPLY_CHARS])

    async def list_endpoints(self) -> list[Endpoint]:
        """Return all endpoints, oldest first."""
        rows = (await self._scope.session.scalars(select(LlmEndpoint).order_by(LlmEndpoint.created_at))).all()
        return [_to_dto(row) for row in rows]

    async def create_endpoint(self, data: EndpointIn) -> Endpoint:
        """Store an endpoint."""
        _check_endpoint(data.kind, data.base_url, data.model)
        row = LlmEndpoint(
            name=data.name,
            kind=data.kind.value,
            model=data.model,
            base_url=data.base_url or None,
            api_key_enc=encrypt_secret(self._scope.settings, data.api_key) if data.api_key else None,
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        await self._scope.session.refresh(row)
        return _to_dto(row)

    async def update_endpoint(self, endpoint_id: str, data: EndpointPatch) -> Endpoint:
        """Change an endpoint."""
        row = await self._get(endpoint_id)
        changes: dict[str, Any] = data.model_dump(exclude_unset=True, by_alias=False)
        if "name" in changes and changes["name"] is not None:
            row.name = changes["name"]
        if "model" in changes and changes["model"] is not None:
            row.model = changes["model"]
        if "base_url" in changes:
            row.base_url = changes["base_url"] or None
        if "api_key" in changes:
            key = changes["api_key"]
            row.api_key_enc = encrypt_secret(self._scope.settings, key) if key else None
        _check_endpoint(EndpointKind(row.kind), row.base_url, row.model)
        await self._scope.session.flush()
        await self._scope.session.refresh(row)
        return _to_dto(row)

    async def delete_endpoint(self, endpoint_id: str) -> None:
        """Delete an endpoint (its role bindings go with it)."""
        row = await self._get(endpoint_id)
        await self._scope.session.execute(delete(LlmRole).where(LlmRole.endpoint_id == row.id))
        await self._scope.session.delete(row)
        await self._scope.session.flush()

    async def _get(self, endpoint_id: str) -> LlmEndpoint:
        row = await self._scope.session.get(LlmEndpoint, endpoint_id)
        if row is None:
            raise NotFoundError(Text("This endpoint does not exist.", "Diesen Endpunkt gibt es nicht."))
        return row

    # Roles -----------------------------------------------------------------------------------------
    async def list_roles(self) -> list[RoleBinding]:
        """Return the binding of every role."""
        rows = {row.role: row for row in (await self._scope.session.scalars(select(LlmRole))).all()}
        return [
            RoleBinding(role=role, endpoint_id=rows[role].endpoint_id if role in rows else None)
            for role in ROLES
        ]

    async def set_role(self, role: Role, data: RoleBindingIn) -> RoleBinding:
        """Bind ``role`` to an endpoint or back to the default."""
        existing = await self._scope.session.get(LlmRole, role)
        if data.endpoint_id is None:
            if existing is not None:
                await self._scope.session.delete(existing)
                await self._scope.session.flush()
            return RoleBinding(role=role)
        endpoint = await self._get(data.endpoint_id)
        if EndpointKind(endpoint.kind) not in role_kinds(role):
            raise ValidationFailedError(
                Text(
                    f"An endpoint of kind {endpoint.kind} cannot take the role {role}.",
                    f"Ein Endpunkt der Art {endpoint.kind} kann die Rolle {role} nicht übernehmen.",
                )
            )
        if existing is None:
            self._scope.session.add(LlmRole(role=role, endpoint_id=endpoint.id))
        else:
            existing.endpoint_id = endpoint.id
        await self._scope.session.flush()
        return RoleBinding(role=role, endpoint_id=endpoint.id)
