# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.foods.ports.FoodService`.

Search asks the local cache (``foods_foods``) first and then every configured :class:`FoodSource` in parallel; an
error of one source is logged and does not affect the others. Every food a source returns is cached (upsert by
``source`` + ``source_id``), so it gets a stable ID, can be added to the diary and works offline later.
"""

import asyncio
import re
import uuid
from collections.abc import Sequence
from typing import Any, Final

import structlog
from sqlalchemy import String, and_, delete, func, select
from sqlalchemy.dialects.postgresql import insert

from halewise.core.errors import ConflictError, NotFoundError, UnavailableError, ValidationFailedError
from halewise.core.i18n import Text
from halewise.core.ids import new_id
from halewise.core.runtime import Scope
from halewise.modules.foods.models import FoodRow
from halewise.modules.foods.ports import (
    NUTRIENT_CODES,
    Food,
    FoodIn,
    FoodSource,
    FoodSourceError,
    Serving,
    SourceFood,
    complete_nutrients,
)

log = structlog.get_logger(__name__)

PORT: Final = "foods.FoodSource"
LOCAL_LIMIT: Final = 50
"""Most cached foods considered per search."""


def to_dto(row: FoodRow) -> Food:
    """Convert a row into the port DTO."""
    return Food(
        id=row.id,
        source=row.source,  # pyright: ignore[reportArgumentType] - stored values are FoodOrigin literals
        source_id=row.source_id,
        barcode=row.barcode,
        name=row.name,
        brand=row.brand,
        nutrients={code: float(value) for code, value in row.nutrients.items()},
        servings=[Serving.model_validate(item) for item in row.servings],
        image_url=row.image_url,
        source_url=row.source_url,
    )


def _like(word: str) -> str:
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def rank(query: str, food: Food) -> tuple[int, int, int]:
    """Sort key of a search result: name match quality, custom foods first, shorter names first."""
    wanted = query.casefold().strip()
    name = food.name.casefold()
    words = [word for word in re.split(r"[^\w]+", name) if word]
    if name == wanted:
        quality = 0
    elif name.startswith(wanted):
        quality = 1
    elif any(word.startswith(wanted) for word in words):
        quality = 2
    elif wanted in name:
        quality = 3
    else:
        quality = 4
    return (quality, 0 if food.source == "custom" else 1, len(name))


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def _check_nutrients(data: FoodIn) -> dict[str, float]:
    unknown = sorted(set(data.nutrients) - NUTRIENT_CODES)
    if unknown:
        names = ", ".join(unknown)
        raise ValidationFailedError(Text(f"Unknown nutrients: {names}.", f"Unbekannte Nährstoffe: {names}."))
    nutrients = complete_nutrients(data.nutrients)
    if "kcal" not in nutrients:
        raise ValidationFailedError(
            Text("Give at least the kcal per 100 g.", "Gib mindestens die kcal pro 100 g an.")
        )
    return nutrients


class FoodServiceImpl:
    """Foods backed by the ``foods_foods`` table and the configured food sources."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    # Sources ---------------------------------------------------------------------------------------
    def _sources(self) -> list[tuple[str, FoodSource]]:
        """Build the sources to ask: the fakes in demo profiles, otherwise the real ones."""
        try:
            entries = self._scope.adapters.resolve_all(PORT)
        except UnavailableError as exc:
            log.warning("food_sources_unavailable", error=str(exc))
            return []
        prefer_fake = entries[0].fake
        return [(entry.name, entry.factory(self._scope)) for entry in entries if entry.fake == prefer_fake]

    async def _search_sources(self, query: str, limit: int) -> list[SourceFood]:
        sources = self._sources()
        results = await asyncio.gather(
            *(source.search(query, limit) for _, source in sources), return_exceptions=True
        )
        foods: list[SourceFood] = []
        for (name, _), result in zip(sources, results, strict=True):
            if isinstance(result, Exception):  # FoodSourceError or a bug in one source: keep the others
                log.warning("food_source_failed", source=name, error=str(result) or type(result).__name__)
                continue
            if isinstance(result, BaseException):
                raise result
            foods.extend(result)
        return foods

    # Cache -----------------------------------------------------------------------------------------
    async def _upsert(self, foods: Sequence[SourceFood]) -> list[Food]:
        """Insert or refresh cached foods; returns them in the given order (duplicates once)."""
        unique: dict[tuple[str, str], SourceFood] = {}
        for food in foods:
            unique.setdefault((food.source, food.source_id), food)
        if not unique:
            return []
        values: list[dict[str, Any]] = [
            {
                "id": new_id(),
                "source": food.source,
                "source_id": food.source_id,
                "barcode": food.barcode,
                "name": food.name,
                "brand": food.brand,
                "nutrients": complete_nutrients(food.nutrients),
                "servings": [serving.model_dump(mode="json") for serving in food.servings],
                "image_url": food.image_url,
            }
            for food in unique.values()
        ]
        statement = insert(FoodRow).values(values)
        refreshed = ("barcode", "name", "brand", "nutrients", "servings", "image_url")
        statement = statement.on_conflict_do_update(
            index_elements=[FoodRow.source, FoodRow.source_id],
            set_={**{column: statement.excluded[column] for column in refreshed}, "updated_at": func.now()},
        ).returning(FoodRow)
        rows = (
            await self._scope.session.scalars(statement, execution_options={"populate_existing": True})
        ).all()
        by_key = {(row.source, row.source_id): row for row in rows}
        return [to_dto(by_key[key]) for key in unique if key in by_key]

    async def _search_local(self, words: list[str]) -> list[Food]:
        text = FoodRow.name + " " + func.coalesce(FoodRow.brand, "").cast(String)
        query = select(FoodRow).where(and_(*(text.ilike(_like(word)) for word in words))).limit(LOCAL_LIMIT)
        rows = (await self._scope.session.scalars(query)).all()
        return [to_dto(row) for row in rows]

    async def _row(self, food_id: str) -> FoodRow:
        row = await self._scope.session.get(FoodRow, food_id) if _is_uuid(food_id) else None
        if row is None:
            raise NotFoundError(Text("This food does not exist.", "Dieses Lebensmittel gibt es nicht."))
        return row

    async def _custom_row(self, food_id: str) -> FoodRow:
        row = await self._row(food_id)
        if row.source != "custom":
            raise ConflictError(
                Text(
                    "Only your own foods can be changed or deleted.",
                    "Nur eigene Lebensmittel lassen sich ändern oder löschen.",
                )
            )
        return row

    # Port ------------------------------------------------------------------------------------------
    async def search(self, query: str, *, limit: int = 20, online: bool = True) -> list[Food]:
        """Search the local cache first, then the sources; results are cached."""
        words = query.split()
        if not words:
            return []
        found: dict[str, Food] = {food.id: food for food in await self._search_local(words)}
        if online:
            for food in await self._upsert(await self._search_sources(query, limit)):
                found[food.id] = food  # the fresh source data wins over the cached copy
        return sorted(found.values(), key=lambda food: rank(query, food))[:limit]

    async def by_barcode(self, barcode: str) -> Food:
        """Return the food with this barcode (local cache, then the sources)."""
        code = barcode.strip()
        row = await self._scope.session.scalar(
            select(FoodRow)
            .where(FoodRow.barcode == code)
            .order_by((FoodRow.source == "custom").desc())
            .limit(1)
        )
        if row is not None:
            return to_dto(row)
        for name, source in self._sources():
            try:
                food = await source.by_barcode(code)
            except FoodSourceError as exc:
                log.warning("food_source_failed", source=name, error=str(exc))
                continue
            if food is not None:
                return (await self._upsert([food]))[0]
        raise NotFoundError(
            Text(
                f"No food was found for the barcode {code}.",
                f"Zum Barcode {code} wurde kein Lebensmittel gefunden.",
            )
        )

    async def get(self, food_id: str) -> Food:
        """Return a stored food."""
        return to_dto(await self._row(food_id))

    async def get_many(self, food_ids: list[str]) -> list[Food]:
        """Return the stored foods with these IDs in the given order (missing ones are skipped)."""
        wanted = [food_id for food_id in dict.fromkeys(food_ids) if _is_uuid(food_id)]
        if not wanted:
            return []
        rows = (await self._scope.session.scalars(select(FoodRow).where(FoodRow.id.in_(wanted)))).all()
        by_id = {row.id: row for row in rows}
        return [to_dto(by_id[food_id]) for food_id in wanted if food_id in by_id]

    async def create(self, data: FoodIn) -> Food:
        """Store a custom food."""
        nutrients = _check_nutrients(data)
        food_id = new_id()
        row = FoodRow(
            id=food_id,
            source="custom",
            source_id=food_id,
            barcode=data.barcode,
            name=data.name.strip(),
            brand=data.brand.strip() if data.brand and data.brand.strip() else None,
            nutrients=nutrients,
            servings=[serving.model_dump(mode="json") for serving in data.servings],
            image_url=None,
            source_url=data.source_url,
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        return to_dto(row)

    async def update(self, food_id: str, data: FoodIn) -> Food:
        """Replace a custom food."""
        row = await self._custom_row(food_id)
        row.nutrients = _check_nutrients(data)
        row.name = data.name.strip()
        row.brand = data.brand.strip() if data.brand and data.brand.strip() else None
        row.barcode = data.barcode
        row.servings = [serving.model_dump(mode="json") for serving in data.servings]
        row.source_url = data.source_url
        await self._scope.session.flush()
        return to_dto(row)

    async def delete(self, food_id: str) -> None:
        """Delete a custom food."""
        row = await self._custom_row(food_id)
        await self._scope.session.execute(delete(FoodRow).where(FoodRow.id == row.id))
