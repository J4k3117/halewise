# SPDX-License-Identifier: AGPL-3.0-only

"""Assistant tools of the ``foods`` module (names ``foods_<verb>``, see ``halewise.core.tools``)."""

from typing import Any

from pydantic import BaseModel, Field

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.i18n import Language, decimal, plural, tr
from halewise.core.runtime import Scope
from halewise.core.tools import ToolSpec
from halewise.modules.foods.ports import Food, FoodIn, FoodService, Serving


class SearchArgs(BaseModel):
    """Arguments of ``foods_search``."""

    query: str = Field(min_length=1, max_length=100, description="Food name, e.g. 'Skyr' or 'Haferflocken'.")
    limit: int = Field(default=5, ge=1, le=20, description="Maximum number of results.")


class CreateArgs(BaseModel):
    """Arguments of ``foods_create``."""

    name: str = Field(min_length=1, max_length=200, description="Name of the food, e.g. 'Omas Linsensuppe'.")
    brand: str | None = Field(default=None, max_length=200, description="Brand or manufacturer.")
    kcal: float = Field(ge=0, le=1000, description="Energy in kcal per 100 g.")
    protein: float | None = Field(default=None, ge=0, le=100, description="Protein in g per 100 g.")
    fat: float | None = Field(default=None, ge=0, le=100, description="Fat in g per 100 g.")
    saturated_fat: float | None = Field(
        default=None, ge=0, le=100, description="Saturated fat in g per 100 g."
    )
    carbs: float | None = Field(default=None, ge=0, le=100, description="Carbohydrates in g per 100 g.")
    sugar: float | None = Field(default=None, ge=0, le=100, description="Sugar in g per 100 g.")
    fiber: float | None = Field(default=None, ge=0, le=100, description="Fibre in g per 100 g.")
    salt: float | None = Field(default=None, ge=0, le=100, description="Salt in g per 100 g.")
    serving_label: str | None = Field(
        default=None, max_length=80, description="Serving name in the user's language, e.g. '1 plate'."
    )
    serving_grams: float | None = Field(default=None, gt=0, le=5000, description="Grams of one serving.")
    micros: dict[str, float] | None = Field(
        default=None,
        description=(
            "Further nutrients per 100 g by code (see /api/foods/nutrients), e.g. {'vitamin_c': 12, 'iron': 2.1, "
            "'calcium': 120} - vitamins and minerals in mg or µg as listed there."
        ),
    )
    source_url: str | None = Field(
        default=None,
        max_length=500,
        description="Web page the values come from (manufacturer page or nutrition table); give it after a web lookup.",
    )
    barcode: str | None = Field(
        default=None,
        pattern=r"^\d{8,14}$",
        description="EAN/UPC of the product (8-14 digits); give it when the user scanned one, so the next scan finds it.",
    )


class DeleteArgs(BaseModel):
    """Arguments of ``foods_delete``."""

    food_id: str = Field(description="ID of a custom food (returned by foods_create).")


def _num(value: float, language: Language) -> str:
    """A number with at most one decimal, trailing zeros dropped (``12.5`` / ``12,5``)."""
    text = f"{value:.1f}".rstrip("0").rstrip(".")
    return decimal(float(text), language, 1 if "." in text else 0)


def brief(food: Food) -> dict[str, Any]:
    """Compact description of a food for the model (values per 100 g)."""
    n = food.nutrients
    return {
        "foodId": food.id,
        "name": food.name,
        "brand": food.brand,
        "source": food.source,
        "per100g": {code: n[code] for code in ("kcal", "protein", "fat", "carbs") if code in n},
        "servings": [serving.model_dump(mode="json") for serving in food.servings],
        "sourceUrl": food.source_url,
    }


async def search(scope: Scope, args: SearchArgs) -> ToolResult:
    """Search the food database."""
    foods = await scope.service(FoodService).search(args.query, limit=args.limit)
    lang = await scope.language()
    query = args.query
    if not foods:
        return ToolResult(
            summary=tr(lang, f'Nothing found for "{query}"', f"Nichts gefunden für „{query}“"),
            data={"foods": []},
        )
    count = len(foods)
    summary = tr(
        lang,
        f'{count} {plural(count, "match", "matches")} for "{query}"',
        f"{count} Treffer für „{query}“",
    )
    return ToolResult(summary=summary, data={"foods": [brief(food) for food in foods]})


async def create(scope: Scope, args: CreateArgs) -> ToolResult:
    """Create a custom food."""
    lang = await scope.language()
    values = args.model_dump(
        include={"kcal", "protein", "fat", "saturated_fat", "carbs", "sugar", "fiber", "salt"}
    )
    servings = (
        [Serving(label=args.serving_label or tr(lang, "1 portion", "1 Portion"), grams=args.serving_grams)]
        if args.serving_grams is not None
        else []
    )
    nutrients = {code: value for code, value in values.items() if value is not None}
    for code, value in (args.micros or {}).items():
        nutrients.setdefault(code, value)
    food = await scope.service(FoodService).create(
        FoodIn(
            name=args.name,
            brand=args.brand,
            nutrients=nutrients,
            servings=servings,
            source_url=args.source_url,
            barcode=args.barcode,
        )
    )
    source = f", {tr(lang, 'source', 'Quelle')}: {food.source_url}" if food.source_url else ""
    kcal = _num(food.nutrients["kcal"], lang)
    return ToolResult(
        summary=tr(lang, "Food created", "Lebensmittel angelegt")
        + f": {food.name} ({kcal} kcal/100 g{source})",
        data=brief(food),
        undo=ToolCall(name="foods_delete", arguments={"food_id": food.id}),
        link="/nutrition",
    )


async def delete(scope: Scope, args: DeleteArgs) -> ToolResult:
    """Delete a custom food (the undo of ``foods_create``)."""
    await scope.service(FoodService).delete(args.food_id)
    return ToolResult(summary=tr(await scope.language(), "Food deleted", "Lebensmittel gelöscht"))


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="foods_search",
        description=(
            "Search the food database (custom and cached foods, Open Food Facts, USDA). Returns IDs, kcal and "
            "macros per 100 g and serving sizes."
        ),
        input_model=SearchArgs,
        handler=search,
    ),
    ToolSpec(
        name="foods_create",
        description="Create a custom food with its nutrients per 100 g and an optional serving size.",
        input_model=CreateArgs,
        handler=create,
        mutates=True,
    ),
    ToolSpec(
        name="foods_delete",
        description="Delete a custom food by its ID.",
        input_model=DeleteArgs,
        handler=delete,
        mutates=True,
    ),
)
