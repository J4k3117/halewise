# SPDX-License-Identifier: AGPL-3.0-only

"""Data migrations of the ``nutrition`` branch."""

import os
import uuid
from collections.abc import AsyncIterator

import pytest
from alembic import command
from sqlalchemy import Connection, make_url, text
from sqlalchemy.pool import NullPool

from halewise.core.db import create_engine
from halewise.core.migrations import alembic_config, migrate


@pytest.fixture
async def empty_database(database_url: str) -> AsyncIterator[str]:
    """An empty database next to the test database (dropped afterwards)."""
    server = make_url(database_url)
    name = f"halewise_nutrition_mig_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    admin = create_engine(
        server.render_as_string(hide_password=False), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with admin.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield server.set(database=name).render_as_string(hide_password=False)
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.dispose()


def _downgrade(connection: Connection, revision: str) -> None:
    command.downgrade(alembic_config(connection), revision)


async def test_budget_history_keeps_the_existing_budget(empty_database: str) -> None:
    await migrate(empty_database, "nutrition_0002")
    engine = create_engine(empty_database, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO nutrition_budgets (id, kcal, protein, fat, carbs, updated_at) "
                    "VALUES (1, 1900, 160, 65, 210, '2026-03-02 10:00+00')"
                )
            )
        await migrate(empty_database, "nutrition_0003")
        async with engine.connect() as conn:
            rows = (await conn.execute(text("SELECT valid_from, kcal, protein FROM nutrition_budgets"))).all()
        assert [(str(row.valid_from), row.kcal, row.protein) for row in rows] == [("2026-03-02", 1900, 160)]

        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO nutrition_budgets (valid_from, kcal, protein, fat, carbs) "
                    "VALUES ('2026-04-01', 1800, 160, 65, 210)"
                )
            )
            await conn.run_sync(_downgrade, "nutrition_0002")
        async with engine.connect() as conn:
            rows = (await conn.execute(text("SELECT id, kcal FROM nutrition_budgets"))).all()
        assert [(row.id, row.kcal) for row in rows] == [(1, 1800)]  # the newest period stays
    finally:
        await engine.dispose()


async def test_estimated_flag_defaults_to_false_for_existing_entries(empty_database: str) -> None:
    await migrate(empty_database, "nutrition_0003")
    engine = create_engine(empty_database, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO nutrition_entries (id, day, meal, food_name, amount_g, nutrients, created_at) "
                    "VALUES (gen_random_uuid(), '2026-03-02', 'lunch', 'Alt', 100, '{\"kcal\": 50}', now())"
                )
            )
        await migrate(empty_database, "nutrition_0004")
        async with engine.connect() as conn:
            rows = (await conn.execute(text("SELECT food_name, estimated FROM nutrition_entries"))).all()
        assert [(row.food_name, row.estimated) for row in rows] == [("Alt", False)]

        async with engine.begin() as conn:
            await conn.run_sync(_downgrade, "nutrition_0003")
        async with engine.connect() as conn:
            columns = (
                await conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'nutrition_entries' AND column_name = 'estimated'"
                    )
                )
            ).all()
        assert columns == []
    finally:
        await engine.dispose()
