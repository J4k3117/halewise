# SPDX-License-Identifier: AGPL-3.0-only

"""Adapter ``foods.FoodSource`` / ``usda``: generic foods with full micronutrients (USDA FoodData Central).

The API key comes from ``[modules.foods] usda_api_key`` in ``halewise.toml``; without one the rate-limited
``DEMO_KEY`` is used. Nutrients are mapped by their FDC nutrient number and converted by unit. USDA reports total
carbohydrates (incl. fibre); we store the available carbohydrates (total minus fibre) like European labels.
"""

from typing import Any, Final

import httpx

from halewise.core.i18n import DEFAULT_LANGUAGE, Language, LanguageSource, Text
from halewise.core.registry import adapter
from halewise.core.runtime import Scope
from halewise.modules.foods.adapters.http import get_json, http_client, to_float
from halewise.modules.foods.ports import NUTRIENTS, Serving, SourceFood, complete_nutrients

SEARCH_URL: Final = "https://api.nal.usda.gov/fdc/v1/foods/search"
DEFAULT_API_KEY: Final = "DEMO_KEY"
GENERIC_TYPES: Final = "Foundation,SR Legacy"
"""Data types of generic foods (complete micronutrients); barcodes need ``Branded``."""
SERVING: Final = Text("1 serving", "1 Portion")
"""Label of the label serving when the food gives no household measure for it."""

NUMBERS: Final[dict[str, str]] = {
    "208": "kcal",
    "203": "protein",
    "204": "fat",
    "606": "saturated_fat",
    "269": "sugar",
    "291": "fiber",
    "307": "sodium",
    "320": "vitamin_a",
    "328": "vitamin_d",
    "323": "vitamin_e",
    "430": "vitamin_k",
    "401": "vitamin_c",
    "404": "vitamin_b1",
    "405": "vitamin_b2",
    "406": "vitamin_b3",
    "410": "vitamin_b5",
    "415": "vitamin_b6",
    "416": "vitamin_b7",
    "435": "vitamin_b9",
    "418": "vitamin_b12",
    "301": "calcium",
    "304": "magnesium",
    "303": "iron",
    "309": "zinc",
    "306": "potassium",
    "305": "phosphorus",
    "314": "iodine",
    "317": "selenium",
    "312": "copper",
    "315": "manganese",
    "601": "cholesterol",
}
"""FDC nutrient number -> our code."""

FALLBACKS: Final[dict[str, tuple[str, ...]]] = {
    "kcal": ("958", "957"),  # Atwater energy of Foundation foods
    "vitamin_b9": ("417",),  # total folate if no DFE
}
"""Numbers used when the preferred one is missing."""

CARBS_TOTAL: Final = "205"
ENERGY_KJ: Final = "268"

_TO_GRAMS: Final[dict[str, float]] = {"G": 1.0, "MG": 1e-3, "UG": 1e-6, "µG": 1e-6, "ΜG": 1e-6}
"""FDC unit names (upper case) -> grams."""
_TARGET_GRAMS: Final[dict[str, float]] = {"g": 1.0, "mg": 1e-3, "µg": 1e-6}
_UNITS: Final[dict[str, str]] = {info.code: info.unit for info in NUTRIENTS}


def _convert(value: float, unit_name: str, code: str) -> float | None:
    target = _UNITS[code]
    unit = unit_name.upper()
    if target == "kcal":
        if unit == "KCAL":
            return value
        return value / 4.184 if unit == "KJ" else None
    source = _TO_GRAMS.get(unit)
    target_factor = _TARGET_GRAMS.get(target)
    if source is None or target_factor is None:
        return None  # e.g. IU
    return value * source / target_factor


def parse_nutrients(items: list[dict[str, Any]]) -> dict[str, float]:
    """Map the ``foodNutrients`` of a search result to our codes (per 100 g)."""
    by_number: dict[str, tuple[float, str]] = {}
    for item in items:
        number = str(item.get("nutrientNumber") or "").strip()
        value = to_float(item.get("value"))
        if number and value is not None:
            by_number.setdefault(number, (value, str(item.get("unitName") or "")))
    values: dict[str, float | None] = {}
    for number, code in NUMBERS.items():
        for candidate in (number, *FALLBACKS.get(code, ())):
            if candidate in by_number:
                value, unit = by_number[candidate]
                values[code] = _convert(value, unit, code)
                break
    if values.get("kcal") is None and ENERGY_KJ in by_number:
        values["kcal"] = _convert(*by_number[ENERGY_KJ], "kcal")
    if CARBS_TOTAL in by_number:
        total = _convert(*by_number[CARBS_TOTAL], "carbs")
        if total is not None:
            fiber = values.get("fiber") or 0.0
            values["carbs"] = max(total - fiber, 0.0)
    return complete_nutrients(values)


def parse_servings(food: dict[str, Any], language: Language = DEFAULT_LANGUAGE) -> list[Serving]:
    """Return household measures (generic foods) or the label serving (branded foods).

    Args:
        food: FoodData Central search result.
        language: Language of the generic label ``1 serving``.
    """
    servings: list[Serving] = []
    for measure in food.get("foodMeasures") or []:
        if not isinstance(measure, dict):
            continue
        label = str(measure.get("disseminationText") or "").strip()
        grams = to_float(measure.get("gramWeight"))
        if label and "not specified" not in label.lower() and grams and 0 < grams <= 5000:
            servings.append(Serving(label=label[:80], grams=round(grams, 1)))
        if len(servings) == 3:
            break
    size = to_float(food.get("servingSize"))
    if (
        not servings
        and size
        and 0 < size <= 5000
        and str(food.get("servingSizeUnit") or "").lower() in ("g", "grm")
    ):
        label = str(food.get("householdServingFullText") or "").strip() or SERVING.get(language)
        servings.append(Serving(label=label[:80], grams=round(size, 1)))
    return servings


def parse_food(food: dict[str, Any], language: Language = DEFAULT_LANGUAGE) -> SourceFood | None:
    """Convert a search result into a :class:`SourceFood` (``None`` without ID or description)."""
    fdc_id = food.get("fdcId")
    name = str(food.get("description") or "").strip()
    if fdc_id is None or not name:
        return None
    barcode = str(food.get("gtinUpc") or "").strip() or None
    brand = str(food.get("brandName") or food.get("brandOwner") or "").strip() or None
    return SourceFood(
        source="usda",
        source_id=str(fdc_id),
        barcode=barcode if barcode and barcode.isdigit() else None,
        name=name[:200],
        brand=brand[:200] if brand else None,
        nutrients=parse_nutrients(
            [item for item in food.get("foodNutrients") or [] if isinstance(item, dict)]
        ),
        servings=parse_servings(food, language),
    )


class UsdaSource:
    """USDA FoodData Central.

    Args:
        client: HTTP client (shared per process).
        api_key: data.gov API key (``DEMO_KEY`` works with a low rate limit).
        language: Source of the user's language for generic serving labels (English without one).
    """

    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str = DEFAULT_API_KEY,
        language: LanguageSource | None = None,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._language = language

    async def _lang(self) -> Language:
        return DEFAULT_LANGUAGE if self._language is None else await self._language.language()

    async def _search(self, query: str, limit: int, data_type: str) -> list[dict[str, Any]]:
        params = {"api_key": self._api_key, "query": query, "pageSize": limit, "dataType": data_type}
        body = await get_json(self._client, SEARCH_URL, params)
        foods = body.get("foods") if isinstance(body, dict) else None
        return [food for food in foods or [] if isinstance(food, dict)]

    async def search(self, query: str, limit: int = 20) -> list[SourceFood]:
        """Search generic foods (Foundation and SR Legacy)."""
        language = await self._lang()
        foods = [parse_food(food, language) for food in await self._search(query, limit, GENERIC_TYPES)]
        return [food for food in foods if food is not None and "kcal" in food.nutrients][:limit]

    async def by_barcode(self, barcode: str) -> SourceFood | None:
        """Look up a branded food by its GTIN/UPC (leading zeros are ignored)."""
        wanted = barcode.lstrip("0")
        for food in await self._search(barcode, 5, "Branded"):
            if str(food.get("gtinUpc") or "").lstrip("0") == wanted:
                return parse_food(food, await self._lang())
        return None


@adapter("foods.FoodSource", "usda", priority=5)
def usda(scope: Scope) -> UsdaSource:
    """Build the adapter with the configured API key."""
    key = scope.settings.modules.options("foods").get("usda_api_key")
    return UsdaSource(
        http_client(scope), key if isinstance(key, str) and key.strip() else DEFAULT_API_KEY, language=scope
    )
