# SPDX-License-Identifier: AGPL-3.0-only

"""Alembic environment of Halewise (``halewise migrate``; see ``halewise.core.migrations``).

All tables of all modules are on ``Base.metadata`` once the module specs are loaded, so autogenerate sees the
whole schema whichever modules are enabled. ``halewise migrate`` passes an open connection; the plain ``alembic``
command (``backend/alembic.ini``) connects with the database URL of the Halewise settings.
"""

import asyncio

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.pool import NullPool

from halewise.core.config import ALL_MODULES, load_settings
from halewise.core.db import Base, create_engine
from halewise.core.registry import load_modules

load_modules(ALL_MODULES)
target_metadata = Base.metadata


def run_migrations(connection: Connection) -> None:
    """Run the migrations on an open connection."""
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_with_settings() -> None:
    """Connect with the database URL of the Halewise settings and run the migrations."""
    engine = create_engine(load_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if (connection := context.config.attributes.get("connection")) is not None:
    run_migrations(connection)
else:
    asyncio.run(run_with_settings())
