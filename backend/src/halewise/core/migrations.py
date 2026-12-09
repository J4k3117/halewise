# SPDX-License-Identifier: AGPL-3.0-only

r"""Database migrations with Alembic: one migration branch per module.

Every module keeps its revisions in ``backend/migrations/versions/<module>/`` with ``branch_labels = ("<module>",)``
on its first revision; ``halewise migrate`` upgrades all ``heads``. Work on different modules therefore never
creates conflicting heads, and a module's migrations belong to the module.

New revision for a module (from ``backend/``)::

    uv run alembic revision --autogenerate -m "add notes" --head body@head --rev-id body_0002
    uv run alembic revision --autogenerate -m "create body" --head base --branch-label body \
    --version-path migrations/versions/body --rev-id body_0001                     # first revision
"""

import os
from pathlib import Path
from typing import Final

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, text
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.pool import NullPool

from halewise.core.config import ALL_MODULES
from halewise.core.db import create_engine

MIGRATIONS_ENV_VAR: Final = "HALEWISE_MIGRATIONS_DIR"
"""Environment variable pointing to the migration scripts (set in the Docker image)."""

SOURCE_MIGRATIONS: Final = Path(__file__).resolve().parents[3] / "migrations"
"""Migration scripts in a source checkout (``backend/migrations``)."""

MIGRATION_LOCK: Final = 0x4845_524B_4D49_4752
"""Advisory lock held while migrating (app and worker may start together)."""


class MigrationsNotFoundError(RuntimeError):
    """The migration scripts cannot be found (set ``HALEWISE_MIGRATIONS_DIR``)."""


def migrations_dir() -> Path:
    """Return the directory with ``env.py`` and ``versions/``."""
    configured = os.environ.get(MIGRATIONS_ENV_VAR)
    path = Path(configured) if configured else SOURCE_MIGRATIONS
    if not (path / "env.py").is_file():
        raise MigrationsNotFoundError(f"no Alembic environment in {path}")
    return path


def alembic_config(connection: Connection | None = None) -> Config:
    """Build the Alembic config: script location plus one version directory per module."""
    root = migrations_dir()
    config = Config()
    config.set_main_option("script_location", str(root))
    locations = [root / "versions" / name for name in ALL_MODULES]
    config.set_main_option("version_locations", " ".join(str(path) for path in locations))
    config.set_main_option("path_separator", "space")
    if connection is not None:
        config.attributes["connection"] = connection
    return config


def _upgrade(connection: Connection, revision: str) -> None:
    connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK})
    command.upgrade(alembic_config(connection), revision)


async def migrate(database_url: str, revision: str = "heads") -> None:
    """Upgrade the database to ``revision`` (default: the head of every module branch)."""
    engine: AsyncEngine = create_engine(database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(_upgrade, revision)
    finally:
        await engine.dispose()
