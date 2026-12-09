# SPDX-License-Identifier: AGPL-3.0-only

"""Database access: async engine, sessions, declarative base and ``create_all``.

Every module owns its tables (prefixed with the module name) and declares them on :class:`Base`. Foreign
keys are allowed inside a module only; across modules tables store plain IDs.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Any, Final

from sqlalchemy import DateTime, MetaData, Table, Text, Uuid, func, make_url, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, mapped_column

from halewise.core.ids import new_id

NAMING_CONVENTION: Final[dict[str, str]] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
"""Deterministic constraint names (needed for Alembic autogenerate)."""


class Base(DeclarativeBase):
    """Declarative base for all Halewise tables.

    Type defaults: ``datetime`` maps to ``timestamptz``, ``dict[str, Any]``/``list[Any]`` to ``JSONB`` and
    ``list[str]`` to ``text[]``.
    """

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy reads this mapping at class creation
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
        list[str]: ARRAY(Text),
    }


UUIDPk = Annotated[str, mapped_column(Uuid(as_uuid=False), primary_key=True, default=new_id)]
"""Primary key: UUIDv7 generated in Python, stored as native ``uuid``, exposed as ``str``."""

UUIDRef = Annotated[str, mapped_column(Uuid(as_uuid=False), index=True)]
"""Indexed reference to another row (an ID only; use an explicit ``ForeignKey`` inside a module)."""

CreatedAt = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.now())]
UpdatedAt = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
]


def create_engine(database_url: str, **kwargs: Any) -> AsyncEngine:
    """Create the async engine (asyncpg) with ``pool_pre_ping``."""
    options: dict[str, Any] = {"pool_pre_ping": True}
    options.update(kwargs)
    return create_async_engine(database_url, **options)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Return a session factory; sessions keep loaded attributes after commit."""
    return async_sessionmaker(engine, expire_on_commit=False)


def libpq_url(database_url: str) -> str:
    """Convert a SQLAlchemy URL into a plain ``postgresql://`` URL (psql, pg_dump)."""
    return make_url(database_url).set(drivername="postgresql").render_as_string(hide_password=False)


SCHEMA_LOCK: Final = 0x4845_5241_4B4C_4553
"""Key of the advisory lock held by :func:`create_all` (``"HALEWISE"``)."""


async def create_all(engine: AsyncEngine, *, tables: Iterable[Table] | None = None) -> None:
    """Create all missing tables (serialized by an advisory lock so app and worker can start together)."""
    selected = list(tables) if tables is not None else None
    async with engine.begin() as conn:
        await conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SCHEMA_LOCK})
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=selected))


async def drop_all(engine: AsyncEngine, *, tables: Iterable[Table] | None = None) -> None:
    """Drop the given tables (default: all tables of :attr:`Base.metadata`)."""
    selected = list(tables) if tables is not None else None
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Base.metadata.drop_all(sync_conn, tables=selected))


async def ping(engine: AsyncEngine) -> None:
    """Run ``SELECT 1``; raises if the database is unreachable."""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
