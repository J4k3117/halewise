# SPDX-License-Identifier: AGPL-3.0-only

"""Shared test fixtures.

Database: every test session creates its own database on the dev/test server (``HALEWISE_TEST_DATABASE_URL``,
default ``postgresql+asyncpg://postgres@127.0.0.1:55433/postgres``), creates all tables and drops the database
afterwards. Tests that use the ``database_url`` fixture are marked ``db`` automatically, so ``pytest -m "not db"``
runs without a database. Start the server with ``scripts/dev-db.sh start``.

Runtimes and scopes (all modules enabled, demo profile, adapters imported):

* ``offline_runtime`` / ``offline_scope``: no database server needed as long as the code under test does not query.
* ``runtime`` / ``db_scope``: against the session's test database. ``db_scope`` is rolled back at the end, so
  commit hooks (event delivery) do not run; use ``runtime.scope()`` for committed units of work. The test
  database is shared by the whole session: assert on the rows a test created, not on totals.

Language: backend texts default to English. ``scope.use_language("de")`` switches one scope; the ``german`` fixture
stores German as the user's language for the whole test (HTTP requests included) and resets it afterwards.
"""

import os
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, make_url, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from halewise.app import create_app
from halewise.core.config import ALL_MODULES, Settings, load_settings
from halewise.core.db import create_all, create_engine
from halewise.core.registry import ModuleSpec, import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, Scope, build_runtime, module_tables
from halewise.modules.settings.models import SettingsValues
from halewise.modules.settings.ports import SettingsService, UserSettingsPatch

TEST_SERVER_ENV = "HALEWISE_TEST_DATABASE_URL"
DEFAULT_TEST_SERVER = "postgresql+asyncpg://postgres@127.0.0.1:55433/postgres"
OFFLINE_DATABASE_URL = "postgresql+asyncpg://postgres@127.0.0.1:1/offline"
"""Unreachable database: offline runtimes fail fast if code under test queries unexpectedly."""

type SettingsFactory = Callable[..., Settings]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Mark every test that needs the database with ``db``."""
    for item in items:
        if "database_url" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.db)


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Ignore the developer's ``HALEWISE_*`` variables and any ``halewise.toml`` in the working directory."""
    for name in list(os.environ):
        if name.startswith("HALEWISE_") and name != TEST_SERVER_ENV:
            monkeypatch.delenv(name)
    workdir = tmp_path / "cwd"
    workdir.mkdir()
    monkeypatch.chdir(workdir)


def all_module_specs() -> list[ModuleSpec]:
    """Load the specs of all modules and import their adapter modules (registrations)."""
    specs = load_modules(ALL_MODULES)
    import_adapter_modules(specs)
    return specs


@pytest.fixture
def make_settings(tmp_path: Path) -> SettingsFactory:
    """Return a factory for test settings (demo profile, temporary data dir, no table creation)."""

    def factory(**overrides: Any) -> Settings:
        values: dict[str, Any] = {
            "profile": "demo",
            "data_dir": tmp_path / "data",
            "db_auto_create": False,
            "allowed_hosts": ["localhost", "testserver"],
        }
        values.update(overrides)
        return load_settings(**values)

    return factory


@pytest.fixture(scope="session")
async def database_url() -> AsyncIterator[str]:
    """Create a fresh database with all tables for this test session; drop it afterwards."""
    tables = module_tables(load_modules(ALL_MODULES))
    server = make_url(os.environ.get(TEST_SERVER_ENV, DEFAULT_TEST_SERVER))
    name = f"halewise_test_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    admin = create_engine(
        server.render_as_string(hide_password=False), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    try:
        async with admin.connect() as conn:
            await conn.execute(text(f'CREATE DATABASE "{name}"'))
    except (OSError, SQLAlchemyError) as exc:
        await admin.dispose()
        pytest.fail(
            f"test database server {server.render_as_string()} is not reachable ({exc}); "
            "start it with: scripts/dev-db.sh start",
            pytrace=False,
        )
    url = server.set(database=name).render_as_string(hide_password=False)
    engine = create_engine(url, poolclass=NullPool)
    try:
        await create_all(engine, tables=tables)
    finally:
        await engine.dispose()
    try:
        yield url
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.dispose()


@pytest.fixture
def db_settings(make_settings: SettingsFactory, database_url: str) -> Settings:
    """Test settings pointing at the session's test database."""
    return make_settings(database_url=database_url)


@pytest.fixture
async def client(db_settings: Settings) -> AsyncIterator[AsyncClient]:
    """HTTP client for an app with all modules, started with its lifespan against the test database."""
    app = create_app(db_settings)
    async with (
        LifespanManager(app) as manager,
        AsyncClient(transport=ASGITransport(app=manager.app), base_url="http://localhost") as http,
    ):
        yield http


@pytest.fixture
def offline_client_factory(make_settings: SettingsFactory) -> Callable[..., AsyncClient]:
    """Return a factory for clients of an app that is never started (no database access)."""

    def factory(**overrides: Any) -> AsyncClient:
        app = create_app(make_settings(**overrides))
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost")

    return factory


@pytest.fixture
async def offline_runtime(make_settings: SettingsFactory) -> AsyncIterator[Runtime]:
    """Runtime with all modules whose database is unreachable (for pure adapters and fakes)."""
    runtime = build_runtime(make_settings(database_url=OFFLINE_DATABASE_URL), all_module_specs())
    try:
        yield runtime
    finally:
        await runtime.aclose()


@pytest.fixture
async def offline_scope(offline_runtime: Runtime) -> AsyncIterator[Scope]:
    """Scope of :func:`offline_runtime`; rolled back (never commits, so it never connects by itself)."""
    async with offline_runtime.sessions() as session:
        yield Scope(runtime=offline_runtime, session=session)
        await session.rollback()


@pytest.fixture
async def runtime(db_settings: Settings) -> AsyncIterator[Runtime]:
    """Runtime with all modules against the session's test database (demo profile)."""
    runtime = build_runtime(db_settings, all_module_specs())
    try:
        yield runtime
    finally:
        await runtime.aclose()


@pytest.fixture
async def db_scope(runtime: Runtime) -> AsyncIterator[Scope]:
    """A unit of work on the test database that is rolled back at the end (commit hooks never run)."""
    async with runtime.sessions() as session:
        yield Scope(runtime=runtime, session=session)
        await session.rollback()


@pytest.fixture
async def german(runtime: Runtime) -> AsyncIterator[None]:
    """Store German as the user's language for this test; afterwards the language is unset (English) again."""
    async with runtime.scope() as scope:
        await scope.service(SettingsService).update(UserSettingsPatch(language="de"))
    try:
        yield
    finally:
        async with runtime.scope() as scope:
            await scope.session.execute(delete(SettingsValues))
