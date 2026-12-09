# SPDX-License-Identifier: AGPL-3.0-only

"""Runtime wiring: the process-wide :class:`Runtime` and the per-request/per-job :class:`Scope`.

``app.py`` builds one :class:`Runtime` from the settings and the enabled module specs. Each request or job gets a
:class:`Scope`: one database session (one transaction) plus access to shared infrastructure and to the services
of other modules, resolved by their port (Protocol) type::

    body = scope.service(BodyService)  # BodyService is the Protocol from body/ports.py
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from datetime import date
from typing import Any, cast
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import Table
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from halewise.contracts.errors import ErrorCode
from halewise.core.clock import Clock, SystemClock, local_date
from halewise.core.config import Settings
from halewise.core.db import create_all, create_engine, create_session_factory
from halewise.core.errors import UnavailableError
from halewise.core.events import EventBus, EventHub
from halewise.core.i18n import DEFAULT_LANGUAGE, Language, LanguageSource
from halewise.core.media import MEDIA_DIR_NAME, MediaStore, ModuleMedia
from halewise.core.registry import ADAPTERS, AdapterRegistry, ModuleSpec, ProcessKind, ServiceFactory
from halewise.core.tools import ToolRegistry

log = structlog.get_logger(__name__)

type CommitHook = Callable[[], Awaitable[object]]


def module_tables(modules: Sequence[ModuleSpec]) -> list[Table]:
    """Return the tables of the given modules."""
    return [table for spec in modules for table in spec.tables]


class ModuleDisabledError(UnavailableError):
    """The requested service belongs to a module that is not enabled."""

    code = ErrorCode.MODULE_DISABLED
    title = "Module disabled"


@dataclass(slots=True, kw_only=True)
class Runtime:
    """Process-wide infrastructure shared by all scopes.

    Attributes:
        settings: Loaded settings.
        modules: Specs of the enabled modules (layer order).
        engine: Async database engine.
        sessions: Session factory bound to :attr:`engine`.
        clock: Time source.
        adapters: Adapter registry (configured with profile and ``[adapters]``).
        services: Service port -> factory (merged from the module specs; extra entries win).
        tools: Assistant tools of the enabled modules.
        components: Process-wide objects of modules, created on first use (see :meth:`component`).
        events: Event delivery of this process.
        media: File store for images (``<data_dir>/media``); modules use :meth:`Scope.media`.
    """

    settings: Settings
    modules: Sequence[ModuleSpec]
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    clock: Clock
    adapters: AdapterRegistry
    services: Mapping[type[Any], ServiceFactory] = field(default_factory=dict)
    tools: ToolRegistry = field(init=False)
    components: dict[str, object] = field(default_factory=dict)
    events: EventHub = field(init=False)
    media: MediaStore = field(init=False)

    def __post_init__(self) -> None:
        merged: dict[type[Any], ServiceFactory] = {}
        for spec in self.modules:
            merged.update(spec.services)
        merged.update(self.services)
        self.services = merged
        self.tools = ToolRegistry(tool for spec in self.modules for tool in spec.tools)
        self.events = EventHub(self, [sub for spec in self.modules for sub in spec.subscriptions])
        self.media = MediaStore(self.settings.data_dir / MEDIA_DIR_NAME)

    @property
    def module_names(self) -> list[str]:
        """Names of the enabled modules."""
        return [spec.name for spec in self.modules]

    async def prepare_schema(self) -> None:
        """Bring the schema up to date at startup (Alembic in ``prod``, else ``create_all``)."""
        if not self.settings.db_auto_create:
            return
        if self.settings.migrate_on_start:
            from halewise.core.migrations import migrate

            await migrate(self.settings.database_url)
        else:
            await create_all(self.engine, tables=module_tables(self.modules))

    @asynccontextmanager
    async def scope(self) -> AsyncIterator["Scope"]:
        """Open a unit of work: commits on success, rolls back on error; commit hooks run afterwards."""
        async with self.sessions() as session:
            scope = Scope(runtime=self, session=session)
            try:
                yield scope
            except BaseException:
                await session.rollback()
                raise
            else:
                await session.commit()
        await scope.run_commit_hooks()

    def component[T](self, key: str, factory: Callable[[], T]) -> T:
        """Return the process-wide component ``key`` (prefixed with the module name), creating it on first use."""
        existing = self.components.get(key)
        if existing is None:
            existing = factory()
            self.components[key] = existing
        return cast(T, existing)

    @asynccontextmanager
    async def lifespan(self, process: ProcessKind) -> AsyncIterator[None]:
        """Enter the module lifespans (exited in reverse layer order)."""
        async with AsyncExitStack() as stack:
            for spec in self.modules:
                if spec.lifespan is not None:
                    await stack.enter_async_context(spec.lifespan(self, process))
            yield

    async def aclose(self) -> None:
        """Close components (newest first) and release pooled database connections."""
        for key, component in reversed(list(self.components.items())):
            closer = getattr(component, "aclose", None)
            if closer is None:
                continue
            try:
                await closer()
            except Exception:
                log.exception("component_close_failed", component=key)
        self.components.clear()
        await self.engine.dispose()


@dataclass(slots=True)
class Scope:
    """One unit of work (request or job): a session plus access to infrastructure and services."""

    runtime: Runtime
    session: AsyncSession
    _services: dict[type[Any], object] = field(default_factory=dict)
    _bus: EventBus | None = None
    _commit_hooks: list[CommitHook] = field(default_factory=list)
    _hook_keys: set[str] = field(default_factory=set)
    _language: Language | None = None

    @property
    def settings(self) -> Settings:
        """Process settings."""
        return self.runtime.settings

    @property
    def clock(self) -> Clock:
        """Time source (never call ``datetime.now()`` in domain code)."""
        return self.runtime.clock

    @property
    def zone(self) -> ZoneInfo:
        """The user's time zone."""
        return self.runtime.settings.zone

    def today(self) -> date:
        """Return the user's current calendar day."""
        return local_date(self.runtime.clock.now(), self.zone)

    async def language(self) -> Language:
        """Return the user's language for texts the backend writes (resolved once per unit of work).

        It comes from the module providing :class:`~halewise.core.i18n.LanguageSource` (``settings``); without
        that module, or if the setting cannot be read, it is :data:`~halewise.core.i18n.DEFAULT_LANGUAGE`.
        """
        if self._language is None:
            language = DEFAULT_LANGUAGE
            if self.has_service(LanguageSource):
                try:
                    language = await self.service(LanguageSource).language()
                except (OSError, TimeoutError, SQLAlchemyError) as exc:  # never break the work for a language
                    log.warning("language_unavailable", error=str(exc))
            self._language = language
        return self._language

    def use_language(self, language: Language) -> None:
        """Fix the language of this unit of work (e.g. a job that already knows it, or a test)."""
        self._language = language

    @property
    def adapters(self) -> AdapterRegistry:
        """Adapter registry."""
        return self.runtime.adapters

    @property
    def bus(self) -> EventBus:
        """Event bus bound to this scope's transaction."""
        if self._bus is None:
            self._bus = self.runtime.events.bus(self)
        return self._bus

    def media(self, module: str) -> ModuleMedia:
        """Return the media namespace of ``module`` (``<data_dir>/media/<module>/``); use only your own.

        Raises:
            ValueError: If ``module`` is not an enabled module.
        """
        if module not in self.runtime.module_names:
            raise ValueError(f"media namespace {module!r} is not an enabled module")
        return self.runtime.media.namespace(module)

    def service[T](self, port: type[T]) -> T:
        """Return the implementation of a service port, built once per scope.

        Raises:
            ModuleDisabledError: If no enabled module provides the port.
        """
        instance = self._services.get(port)
        if instance is None:
            factory = self.runtime.services.get(port)
            if factory is None:
                raise ModuleDisabledError(f"no enabled module provides {port.__name__}")
            instance = factory(self)
            self._services[port] = instance
        return cast(T, instance)

    def has_service(self, port: type[Any]) -> bool:
        """Return whether an enabled module provides ``port``."""
        return port in self.runtime.services

    def on_commit(self, hook: CommitHook, *, key: str | None = None) -> None:
        """Run ``hook`` after this unit of work committed (not at all if it rolls back)."""
        if key is not None:
            if key in self._hook_keys:
                return
            self._hook_keys.add(key)
        self._commit_hooks.append(hook)

    async def run_commit_hooks(self) -> None:
        """Run the registered commit hooks in order (called by :meth:`Runtime.scope`)."""
        hooks, self._commit_hooks = self._commit_hooks, []
        self._hook_keys.clear()
        for hook in hooks:
            try:
                await hook()
            except Exception:
                log.exception("commit_hook_failed", hook=getattr(hook, "__qualname__", repr(hook)))


def build_runtime(
    settings: Settings,
    modules: Sequence[ModuleSpec],
    *,
    adapters: AdapterRegistry | None = None,
    clock: Clock | None = None,
    engine: AsyncEngine | None = None,
    services: Mapping[type[Any], ServiceFactory] | None = None,
) -> Runtime:
    """Build a runtime with default infrastructure; every part can be replaced (tests, demo seed).

    ``services`` adds or replaces service factories (port -> factory) on top of the module specs.
    """
    registry = adapters if adapters is not None else ADAPTERS
    registry.configure(profile=settings.profile, selection=settings.adapters)
    for problem in registry.selection_problems([spec.name for spec in modules]):
        log.warning("adapter_selection_problem", problem=problem)
    db_engine = engine if engine is not None else create_engine(settings.database_url)
    return Runtime(
        settings=settings,
        modules=list(modules),
        engine=db_engine,
        sessions=create_session_factory(db_engine),
        clock=clock if clock is not None else SystemClock(),
        adapters=registry,
        services=dict(services or {}),
    )
