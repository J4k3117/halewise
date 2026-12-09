# SPDX-License-Identifier: AGPL-3.0-only

"""The Alembic branches of all modules produce exactly the schema of the models (no forgotten migration)."""

import os
import uuid

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, make_url, text
from sqlalchemy.pool import NullPool

from halewise.core.config import ALL_MODULES
from halewise.core.db import Base, create_engine
from halewise.core.migrations import migrate
from halewise.core.registry import load_modules


def _diff(connection: Connection) -> list[object]:
    return compare_metadata(MigrationContext.configure(connection), Base.metadata)


async def test_migrations_match_the_models(database_url: str) -> None:
    load_modules(ALL_MODULES)
    server = make_url(database_url)
    name = f"halewise_mig_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    admin = create_engine(
        server.render_as_string(hide_password=False), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with admin.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = server.set(database=name).render_as_string(hide_password=False)
    try:
        await migrate(url)
        engine = create_engine(url, poolclass=NullPool)
        try:
            async with engine.connect() as conn:
                diff = await conn.run_sync(_diff)
        finally:
            await engine.dispose()
        assert diff == [], "models and migrations differ - add a migration (see halewise.core.migrations)"
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.dispose()
