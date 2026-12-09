# SPDX-License-Identifier: AGPL-3.0-only

"""Plug-in registries: modules (:class:`ModuleSpec`) and adapters (:func:`adapter`).

Modules
    Every module exports ``MODULE = ModuleSpec(...)`` in ``halewise/modules/<name>/module.py``. ``app.py`` and
    ``worker.py`` load the specs of enabled modules (``[modules].enabled``) with :func:`load_modules`; nobody
    edits them to add a module. Loading is dynamic (by name), so the core never imports a module statically.

Adapters
    Implementations of a port register with ``@adapter("<module>.<Port>", "<name>", requires=[...])``.
    ``requires`` lists importable top-level packages; if one is missing the adapter is *unavailable* - the
    app still starts and ``/api/system/capabilities`` reports it. Adapter modules must therefore import
    optional packages lazily (inside functions).

    Resolution order for a port: explicit name > ``[adapters]`` config > profile default. Profile defaults:
    ``demo``/``cloud`` prefer fakes, ``dev`` prefers real adapters and falls back to fakes, ``prod`` never
    picks a fake implicitly.

    Real adapters registered with ``demo=True`` contact no external service themselves (pure logic, the
    database, other ports - e.g. the weight trend or the volume analysis). The fake profiles rank them
    *before* the fakes, so the walking skeleton exercises real logic while external dependencies (language
    models, food databases, health sync) stay faked.

Adapter factories
    The registry does not prescribe constructor arguments; each port documents how its adapters are built
    (e.g. ``factory()`` for pure ports, ``factory(scope)`` for adapters that need the database, blobs or
    other services). Keep factories cheap: they are called per unit of work.
"""

import importlib
import importlib.util
import re
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Final, Literal

import structlog
from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import Table

from halewise.contracts.errors import ErrorCode
from halewise.core.config import FAKE_PROFILES, Profile
from halewise.core.db import Base
from halewise.core.errors import UnavailableError
from halewise.core.events import Subscription
from halewise.core.tools import ToolSpec

if TYPE_CHECKING:
    from halewise.core.runtime import Runtime, Scope

log = structlog.get_logger(__name__)

MODULE_PACKAGE: Final = "halewise.modules"
"""Package that contains one sub-package per module."""

_PORT_PATTERN: Final = re.compile(r"^[a-z][a-z0-9_]*\.[A-Z][A-Za-z0-9]*$")
_NAME_PATTERN: Final = re.compile(r"^[a-z][a-z0-9_]*$")

type ServiceFactory = Callable[[Scope], object]
"""Builds a module service for one unit of work (request or job)."""

type JobHandler = Callable[[Any, Any], Awaitable[None]]
"""``async def handler(ctx: JobContext, payload) -> None`` (``JobContext`` is defined by the jobs module)."""

type ProcessKind = Literal["app", "worker", "cli"]
"""Kind of process a runtime lives in (the API server, the background worker or a one-off CLI command)."""

type ModuleLifespan = Callable[[Runtime, ProcessKind], AbstractAsyncContextManager[None]]
"""Startup/shutdown hook of a module: entered after the core started, exited before it stops."""

type FeatureGate = Callable[[Scope], Awaitable[Mapping[str, bool]]]
"""Runtime switch of a module's features (e.g. a user setting): feature name -> on; ANDed with the static check."""


class ModuleSpecError(ValueError):
    """A ``ModuleSpec`` violates the module conventions."""


class ModuleLoadError(RuntimeError):
    """A module could not be loaded."""


class AdapterNotFoundError(UnavailableError):
    """No adapter with the requested port/name is registered."""

    code = ErrorCode.ADAPTER_UNAVAILABLE
    title = "Adapter not found"


class AdapterUnavailableError(UnavailableError):
    """The requested adapter exists but a required package is missing."""

    code = ErrorCode.ADAPTER_UNAVAILABLE
    title = "Adapter unavailable"


# --------------------------------------------------------------------------------------------------
# Modules
# --------------------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True, kw_only=True)
class JobDefinition:
    """A background job kind provided by a module.

    Attributes:
        kind: Unique job kind, prefixed with the module name (``"ingest.parse_source"``).
        handler: ``async def handler(ctx, payload)``.
        payload_model: Optional Pydantic model the payload is validated against.
        resource: Default resource lane (``cpu``, ``llm``, ``sync``).
        description: One line for logs and the Studio queue.
    """

    kind: str
    handler: JobHandler
    payload_model: type[BaseModel] | None = None
    resource: str = "cpu"
    description: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class ModuleSpec:
    """Everything the app and the worker need to know about a module.

    Attributes:
        name: Module name; also the table prefix and the namespace of job kinds, subscriptions and tools.
        layer: Layer 1-6 (docs/architecture/index.md).
        router: FastAPI router with the module's endpoints (paths relative to ``prefix``).
        prefix: Mount point of the router (default ``/api``).
        models: SQLAlchemy models (tables) owned by the module.
        jobs: Background job kinds.
        subscriptions: Event subscriptions.
        settings_model: Pydantic model of the module's *user* settings (rendered as a form in the UI).
        tools: Assistant tools the coach may call (``<module>_<verb>``, defined in ``tools.py``).
        adapters: Dotted module paths to import so their ``@adapter`` registrations run.
        capabilities: Feature name -> ports that must resolve for the feature to be available.
        services: Service port (Protocol from ``ports.py``) -> factory building the implementation.
        lifespan: Optional startup/shutdown hook, entered by the app, the worker and CLI commands (it gets
            the process kind, e.g. to run a job worker loop only in the worker process).
        feature_gate: Optional runtime check of :attr:`capabilities` (e.g. a feature switched off in the user
            settings); ``/api/system/capabilities`` reports a feature as available only if its ports resolve
            *and* the gate says so.
    """

    name: str
    layer: int
    router: APIRouter | None = None
    prefix: str = "/api"
    models: tuple[type[Base], ...] = ()
    jobs: tuple[JobDefinition, ...] = ()
    subscriptions: tuple[Subscription, ...] = ()
    settings_model: type[BaseModel] | None = None
    tools: tuple[ToolSpec, ...] = ()
    adapters: tuple[str, ...] = ()
    capabilities: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    services: Mapping[type[Any], ServiceFactory] = field(default_factory=dict)
    lifespan: ModuleLifespan | None = None
    feature_gate: FeatureGate | None = None

    def __post_init__(self) -> None:
        if not _NAME_PATTERN.match(self.name):
            raise ModuleSpecError(f"invalid module name {self.name!r}")
        if not 1 <= self.layer <= 6:
            raise ModuleSpecError(f"{self.name}: layer must be 1..6, got {self.layer}")
        prefix = f"{self.name}_"
        for table in self.tables:
            if not table.name.startswith(prefix):
                raise ModuleSpecError(f"{self.name}: table {table.name!r} must start with {prefix!r}")
            for fk in table.foreign_keys:
                if not fk.column.table.name.startswith(prefix):
                    raise ModuleSpecError(
                        f"{self.name}: foreign key {table.name}.{fk.parent.name} crosses the module boundary"
                    )
        namespace = f"{self.name}."
        names = [job.kind for job in self.jobs] + [sub.name for sub in self.subscriptions]
        names += list(self.capabilities)
        for item in names:
            if not item.startswith(namespace):
                raise ModuleSpecError(f"{self.name}: {item!r} must start with {namespace!r}")
        for tool in self.tools:
            if tool.module != self.name:
                raise ModuleSpecError(f"{self.name}: tool {tool.name!r} must start with {self.name + '_'!r}")
        if len(set(names)) != len(names):
            raise ModuleSpecError(f"{self.name}: job kinds, subscription and capability names must be unique")

    @property
    def tables(self) -> list[Table]:
        """Tables of :attr:`models`."""
        tables: list[Table] = []
        for model in self.models:
            table = model.__table__
            if not isinstance(table, Table):
                raise ModuleSpecError(f"{self.name}: {model.__name__} is not mapped to a table")
            tables.append(table)
        return tables


def load_module(name: str) -> ModuleSpec:
    """Import ``halewise.modules.<name>.module`` and return its ``MODULE``.

    Raises:
        ModuleLoadError: If the module does not exist or exports no valid spec.
    """
    dotted = f"{MODULE_PACKAGE}.{name}.module"
    try:
        module = importlib.import_module(dotted)
    except ModuleNotFoundError as exc:
        raise ModuleLoadError(f"module {name!r} not found ({dotted})") from exc
    spec = getattr(module, "MODULE", None)
    if not isinstance(spec, ModuleSpec):
        raise ModuleLoadError(f"{dotted} must define MODULE = ModuleSpec(...)")
    if spec.name != name:
        raise ModuleLoadError(f"{dotted} declares name {spec.name!r}")
    return spec


def load_modules(names: Iterable[str]) -> list[ModuleSpec]:
    """Load the specs of the given modules, ordered by layer and name.

    Raises:
        ModuleLoadError: If a module cannot be loaded or two modules register the same service/job kind.
    """
    specs = sorted((load_module(name) for name in dict.fromkeys(names)), key=lambda s: (s.layer, s.name))
    seen_services: dict[type[Any], str] = {}
    seen_jobs: dict[str, str] = {}
    for spec in specs:
        for port in spec.services:
            if port in seen_services:
                raise ModuleLoadError(
                    f"service {port.__name__} provided by {seen_services[port]} and {spec.name}"
                )
            seen_services[port] = spec.name
        for job in spec.jobs:
            if job.kind in seen_jobs:
                raise ModuleLoadError(f"job kind {job.kind!r} defined twice")
            seen_jobs[job.kind] = spec.name
    return specs


def import_adapter_modules(specs: Iterable[ModuleSpec]) -> dict[str, str]:
    """Import the adapter modules listed by the specs so their registrations run.

    Import errors are logged and returned instead of raised: a broken optional adapter must not stop the app.

    Returns:
        Mapping of dotted module path to error message for modules that failed to import.
    """
    failures: dict[str, str] = {}
    for spec in specs:
        for dotted in spec.adapters:
            try:
                importlib.import_module(dotted)
            except ImportError as exc:
                failures[dotted] = str(exc)
                log.warning("adapter_import_failed", module=spec.name, adapter_module=dotted, error=str(exc))
    return failures


# --------------------------------------------------------------------------------------------------
# Adapters
# --------------------------------------------------------------------------------------------------
def is_importable(package: str) -> bool:
    """Return whether ``package`` can be imported (checked with :func:`importlib.util.find_spec`)."""
    try:
        return importlib.util.find_spec(package) is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True, slots=True)
class AdapterEntry:
    """A registered adapter.

    Attributes:
        port: Port name, ``"<module>.<Port>"``.
        name: Adapter name, unique per port.
        factory: Class or callable that builds the adapter (the caller passes constructor arguments).
        requires: Importable packages the adapter needs.
        missing: Packages of ``requires`` that are not installed.
        fake: Whether this is a test double preferred by the ``demo``/``cloud`` profiles.
        priority: Higher wins among available adapters of the same kind (fake/real).
        order: Registration order (tie breaker).
        demo: Real adapter that needs no external service itself; the fake profiles rank it before fakes.
    """

    port: str
    name: str
    factory: Callable[..., Any]
    requires: tuple[str, ...]
    missing: tuple[str, ...]
    fake: bool
    priority: int
    order: int
    demo: bool = False

    @property
    def available(self) -> bool:
        """Whether all required packages are installed."""
        return not self.missing


@dataclass(frozen=True, slots=True)
class PortStatus:
    """Resolution status of one port (for ``/api/system/capabilities``)."""

    port: str
    selected: str | None
    error: str | None
    adapters: tuple[AdapterEntry, ...]


class AdapterRegistry:
    """Registry of port implementations with profile- and config-aware resolution.

    Args:
        importable: Availability check for required packages (injectable for tests).
    """

    def __init__(self, importable: Callable[[str], bool] = is_importable) -> None:
        self._importable = importable
        self._entries: dict[str, dict[str, AdapterEntry]] = {}
        self._counter = 0
        self._profile: Profile = "dev"
        self._selection: dict[str, tuple[str, ...]] = {}

    # Registration ----------------------------------------------------------------------------------
    def register(
        self,
        port: str,
        name: str,
        factory: Callable[..., Any],
        *,
        requires: Sequence[str] = (),
        fake: bool | None = None,
        priority: int = 0,
        demo: bool = False,
    ) -> AdapterEntry:
        """Register ``factory`` as adapter ``name`` for ``port``.

        Args:
            port: ``"<module>.<Port>"``, e.g. ``"foods.FoodSource"``.
            name: Adapter name, e.g. ``"open_food_facts"``.
            factory: Class or callable building the adapter.
            requires: Importable packages the adapter needs.
            fake: Mark as test double; defaults to ``name == "fake"``.
            priority: Preference among adapters of the same kind.
            demo: Real adapter without external dependencies of its own (pure logic, database, other
                ports); the ``demo``/``cloud`` profiles use it before the fakes.

        Returns:
            The new entry.

        Raises:
            ValueError: On malformed names, a fake marked ``demo`` or a conflicting registration.
        """
        if not _PORT_PATTERN.match(port):
            raise ValueError(f"port must look like 'module.PortName', got {port!r}")
        if not _NAME_PATTERN.match(name):
            raise ValueError(f"adapter name must be snake_case, got {name!r}")
        is_fake = (name == "fake") if fake is None else fake
        if is_fake and demo:
            raise ValueError(
                f"adapter {port}/{name}: a fake cannot be marked demo (demo marks real adapters)"
            )
        existing = self._entries.get(port, {}).get(name)
        if existing is not None:
            if _qualname(existing.factory) == _qualname(factory):
                return existing  # the defining module was imported again
            raise ValueError(f"adapter {port}/{name} is already registered by {_qualname(existing.factory)}")
        self._counter += 1
        entry = AdapterEntry(
            port=port,
            name=name,
            factory=factory,
            requires=tuple(requires),
            missing=tuple(package for package in requires if not self._importable(package)),
            fake=is_fake,
            priority=priority,
            order=self._counter,
            demo=demo,
        )
        self._entries.setdefault(port, {})[name] = entry
        return entry

    def adapter[F: Callable[..., Any]](
        self,
        port: str,
        name: str,
        *,
        requires: Sequence[str] = (),
        fake: bool | None = None,
        priority: int = 0,
        demo: bool = False,
    ) -> Callable[[F], F]:
        """Decorator form of :meth:`register`."""

        def decorate(factory: F) -> F:
            self.register(port, name, factory, requires=requires, fake=fake, priority=priority, demo=demo)
            return factory

        return decorate

    # Configuration ---------------------------------------------------------------------------------
    def configure(
        self, *, profile: Profile, selection: Mapping[str, str | Sequence[str]] | None = None
    ) -> None:
        """Set the profile and the ``[adapters]`` selection used by :meth:`resolve`."""
        self._profile = profile
        self._selection = {
            port: (choice,) if isinstance(choice, str) else tuple(choice)
            for port, choice in (selection or {}).items()
        }

    def selection_problems(self, enabled_modules: Sequence[str] | None = None) -> list[str]:
        """Return problems of the ``[adapters]`` selection (MOD-07): unknown ports and unknown adapter names.

        Args:
            enabled_modules: Modules that run; a port of a known but disabled module is no problem (its adapters
                are simply not imported).

        Returns:
            German messages, empty when every key names a registered port and adapter.
        """
        enabled = set(enabled_modules) if enabled_modules is not None else None
        problems: list[str] = []
        for port, choices in self._selection.items():
            module = port.split(".", 1)[0]
            if port not in self._entries:
                if enabled is not None and module not in enabled and "." in port:
                    continue  # the module is off (or unknown - the module list is checked elsewhere)
                problems.append(f"[adapters] names the unknown port {port!r} (typo?)")
                continue
            known = self._entries[port]
            problems.extend(
                f"[adapters] {port!r}: no adapter {choice!r} (available: {', '.join(sorted(known))})"
                for choice in choices
                if choice not in known
            )
        return problems

    # Queries ---------------------------------------------------------------------------------------
    def ports(self) -> list[str]:
        """Return all ports with at least one registered adapter."""
        return sorted(self._entries)

    def entries(self, port: str) -> list[AdapterEntry]:
        """Return the adapters of ``port`` in registration order."""
        return sorted(self._entries.get(port, {}).values(), key=lambda entry: entry.order)

    def get(self, port: str, name: str) -> AdapterEntry:
        """Return a specific adapter entry (available or not).

        Raises:
            AdapterNotFoundError: If it is not registered.
        """
        entry = self._entries.get(port, {}).get(name)
        if entry is None:
            raise AdapterNotFoundError(f"no adapter {name!r} registered for port {port}")
        return entry

    def resolve(self, port: str, name: str | None = None) -> AdapterEntry:
        """Pick the adapter to use for ``port``.

        Args:
            port: Port name.
            name: Explicit adapter name (e.g. a user's choice); bypasses config and profile defaults.

        Returns:
            An available adapter entry; build it with ``entry.factory(...)``.

        Raises:
            AdapterNotFoundError: If the port or the named/configured adapter is unknown.
            AdapterUnavailableError: If no suitable adapter is available.
        """
        candidates = self.resolve_all(port, name=name)
        return candidates[0]

    def resolve_all(self, port: str, name: str | None = None) -> list[AdapterEntry]:
        """Return all usable adapters of ``port`` in preference order (for chains such as parsers).

        Raises:
            AdapterNotFoundError: If the port or a named/configured adapter is unknown.
            AdapterUnavailableError: If none is usable.
        """
        if not self._entries.get(port):
            raise AdapterNotFoundError(f"no adapters registered for port {port}")
        if name is not None:
            entry = self.get(port, name)
            if not entry.available:
                raise AdapterUnavailableError(f"{port}/{name} needs: {', '.join(entry.missing)}")
            return [entry]
        configured = self._selection.get(port)
        if configured:
            entries = [self.get(port, choice) for choice in configured]
            usable = [entry for entry in entries if entry.available]
            if not usable:
                missing = "; ".join(f"{e.name} needs {', '.join(e.missing)}" for e in entries)
                raise AdapterUnavailableError(f"no configured adapter for {port} is available ({missing})")
            return usable
        ranked = sorted(self._entries[port].values(), key=lambda entry: (-entry.priority, entry.order))
        available = [entry for entry in ranked if entry.available]
        fakes = [entry for entry in available if entry.fake]
        reals = [entry for entry in available if not entry.fake]
        if self._profile in FAKE_PROFILES:
            demo_reals = [entry for entry in reals if entry.demo]
            usable = demo_reals + fakes + [entry for entry in reals if not entry.demo]
        elif self._profile == "prod":
            usable = reals
        else:
            usable = reals + fakes
        if not usable:
            raise AdapterUnavailableError(f"no usable adapter for {port} in profile {self._profile!r}")
        return usable

    def describe(self) -> list[PortStatus]:
        """Return the status of every port (selected adapter or the resolution error)."""
        statuses: list[PortStatus] = []
        for port in self.ports():
            try:
                selected: str | None = self.resolve(port).name
                error = None
            except UnavailableError as exc:
                selected, error = None, str(exc)
            statuses.append(
                PortStatus(port=port, selected=selected, error=error, adapters=tuple(self.entries(port)))
            )
        return statuses

    def is_resolvable(self, port: str) -> bool:
        """Return whether :meth:`resolve` would succeed for ``port``."""
        try:
            self.resolve(port)
        except UnavailableError:
            return False
        return True


def _qualname(obj: object) -> str:
    return f"{getattr(obj, '__module__', '?')}.{getattr(obj, '__qualname__', repr(obj))}"


ADAPTERS: Final = AdapterRegistry()
"""Default registry that ``@adapter`` registers into."""


def adapter[F: Callable[..., Any]](
    port: str,
    name: str,
    *,
    requires: Sequence[str] = (),
    fake: bool | None = None,
    priority: int = 0,
    demo: bool = False,
) -> Callable[[F], F]:
    """Register the decorated class or factory as adapter ``name`` for ``port`` in :data:`ADAPTERS`.

    Example:
        .. code-block:: python

            @adapter("foods.FoodSource", "open_food_facts", requires=["open_food_facts"])
            class OpenFoodFactsSource: ...

    Args:
        port: ``"<module>.<Port>"``.
        name: Adapter name (snake_case).
        requires: Importable packages the adapter needs; missing ones make it unavailable.
        fake: Mark as test double (default: ``name == "fake"``).
        priority: Preference among adapters of the same kind.
        demo: Real adapter without external dependencies of its own; the fake profiles use it before fakes.

    Returns:
        A decorator returning its argument unchanged.
    """
    return ADAPTERS.adapter(port, name, requires=requires, fake=fake, priority=priority, demo=demo)
