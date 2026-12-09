# SPDX-License-Identifier: AGPL-3.0-only

"""Adapter ``foods.FoodSource`` / ``open_food_facts``: packaged products by barcode and name (world.openfoodfacts.org).

Open Food Facts stores nutrients per 100 g in grams (``<key>_100g``) except energy (``energy-kcal_100g``; ``energy_100g``
is kJ). Products without a name are skipped; search results also need a kcal value.

Search uses the search service (``search.openfoodfacts.org``, "search-a-licious"); the old ``cgi/search.pl`` is only a
fallback - it is often overloaded and answers 503.
"""

import re
from typing import Any, Final

import httpx
import structlog

from halewise.core.i18n import DEFAULT_LANGUAGE, Language, LanguageSource, Text
from halewise.core.registry import adapter
from halewise.core.runtime import Scope
from halewise.modules.foods.adapters.http import get_json, http_client, to_float
from halewise.modules.foods.ports import FoodSourceError, Serving, SourceFood, complete_nutrients

PRODUCT_URL: Final = "https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
SEARCH_URL: Final = "https://search.openfoodfacts.org/search"
LEGACY_SEARCH_URL: Final = "https://world.openfoodfacts.org/cgi/search.pl"
FIELDS: Final = (
    "code,product_name,product_name_de,generic_name_de,brands,nutriments,serving_size,serving_quantity,"
    "product_quantity,product_quantity_unit,image_front_small_url,image_url"
)
KJ_PER_KCAL: Final = 4.184

_MG: Final = 1000.0
_UG: Final = 1_000_000.0
NUTRIMENTS: Final[dict[str, tuple[tuple[str, ...], float]]] = {
    "protein": (("proteins",), 1.0),
    "fat": (("fat",), 1.0),
    "saturated_fat": (("saturated-fat",), 1.0),
    "carbs": (("carbohydrates",), 1.0),
    "sugar": (("sugars",), 1.0),
    "fiber": (("fiber",), 1.0),
    "salt": (("salt",), 1.0),
    "sodium": (("sodium",), _MG),
    "vitamin_a": (("vitamin-a",), _UG),
    "vitamin_d": (("vitamin-d",), _UG),
    "vitamin_e": (("vitamin-e",), _MG),
    "vitamin_k": (("vitamin-k",), _UG),
    "vitamin_c": (("vitamin-c",), _MG),
    "vitamin_b1": (("vitamin-b1",), _MG),
    "vitamin_b2": (("vitamin-b2",), _MG),
    "vitamin_b3": (("vitamin-pp",), _MG),
    "vitamin_b5": (("pantothenic-acid",), _MG),
    "vitamin_b6": (("vitamin-b6",), _MG),
    "vitamin_b7": (("biotin",), _UG),
    "vitamin_b9": (("vitamin-b9", "folates"), _UG),
    "vitamin_b12": (("vitamin-b12",), _UG),
    "calcium": (("calcium",), _MG),
    "magnesium": (("magnesium",), _MG),
    "iron": (("iron",), _MG),
    "zinc": (("zinc",), _MG),
    "potassium": (("potassium",), _MG),
    "phosphorus": (("phosphorus",), _MG),
    "iodine": (("iodine",), _UG),
    "selenium": (("selenium",), _UG),
    "copper": (("copper",), _MG),
    "manganese": (("manganese",), _MG),
    "cholesterol": (("cholesterol",), _MG),
}
"""Our code -> (Open Food Facts keys in preference order, factor from grams to our unit)."""

log = structlog.get_logger(__name__)

_PLAIN_AMOUNT: Final = re.compile(r"^\s*[\d.,]+\s*(g|gr|ml)?\s*$", re.IGNORECASE)

SERVING: Final = Text("1 serving", "1 Portion")
"""Label of the serving when the product gives no usable name for it."""
PACKAGE: Final = Text("1 package", "1 Packung")
"""Label of the whole package."""


def parse_nutriments(nutriments: dict[str, Any]) -> dict[str, float]:
    """Map the ``nutriments`` object of a product to our codes (per 100 g)."""
    values: dict[str, float | None] = {}
    kcal = to_float(nutriments.get("energy-kcal_100g"))
    if kcal is None and (kj := to_float(nutriments.get("energy_100g"))) is not None:
        kcal = kj / KJ_PER_KCAL
    values["kcal"] = kcal
    for code, (keys, factor) in NUTRIMENTS.items():
        for key in keys:
            amount = to_float(nutriments.get(f"{key}_100g"))
            if amount is not None:
                values[code] = amount * factor
                break
    return complete_nutrients(values)


def parse_servings(product: dict[str, Any], language: Language = DEFAULT_LANGUAGE) -> list[Serving]:
    """Return the serving and the package size of a product, if given in grams.

    Args:
        product: Open Food Facts product.
        language: Language of the generic labels (``1 serving``, ``1 package``).
    """
    servings: list[Serving] = []
    serving_grams = to_float(product.get("serving_quantity"))
    if serving_grams is not None and 0 < serving_grams <= 5000:
        size = str(product.get("serving_size") or "").strip()
        label = size if size and not _PLAIN_AMOUNT.match(size) and len(size) <= 80 else SERVING.get(language)
        servings.append(Serving(label=label, grams=round(serving_grams, 1)))
    package = to_float(product.get("product_quantity"))
    unit = str(product.get("product_quantity_unit") or "g").lower()
    if package is not None and unit == "g" and 0 < package <= 5000 and package != serving_grams:
        servings.append(Serving(label=PACKAGE.get(language), grams=round(package, 1)))
    return servings


def parse_product(
    product: dict[str, Any], barcode: str | None = None, language: Language = DEFAULT_LANGUAGE
) -> SourceFood | None:
    """Convert an Open Food Facts product into a :class:`SourceFood` (``None`` without code or name)."""
    code = str(product.get("code") or barcode or "").strip()
    name = str(product.get("product_name_de") or product.get("product_name") or "").strip()
    if not code or not name or len(code) > 64:
        return None
    raw_brands = product.get("brands") or ""
    brands = raw_brands if isinstance(raw_brands, list) else str(raw_brands).split(",")
    brand = str(brands[0]).strip() or None if brands else None
    image = product.get("image_front_small_url") or product.get("image_url")
    return SourceFood(
        source="open_food_facts",
        source_id=code,
        barcode=code if code.isdigit() else None,
        name=name[:200],
        brand=brand[:200] if brand else None,
        nutrients=parse_nutriments(product.get("nutriments") or {}),
        servings=parse_servings(product, language),
        image_url=image if isinstance(image, str) and image.startswith("https://") else None,
    )


class OpenFoodFactsSource:
    """Open Food Facts (no key; identifies itself with the Halewise user agent).

    Args:
        client: HTTP client (shared per process).
        language: Source of the user's language for generic serving labels (English without one).
    """

    def __init__(self, client: httpx.AsyncClient, language: LanguageSource | None = None) -> None:
        self._client = client
        self._language = language

    async def _lang(self) -> Language:
        return DEFAULT_LANGUAGE if self._language is None else await self._language.language()

    async def search(self, query: str, limit: int = 20) -> list[SourceFood]:
        """Full-text search (German names preferred); falls back to the legacy search if the service fails."""
        try:
            body = await get_json(
                self._client,
                SEARCH_URL,
                {"q": query, "langs": "de", "page_size": limit, "fields": FIELDS},
            )
            products = body.get("hits") if isinstance(body, dict) else None
        except FoodSourceError as exc:
            log.info("off_search_fallback", error=str(exc))
            products = await self._legacy_search(query, limit)
        return self._foods(products, limit, await self._lang())

    async def _legacy_search(self, query: str, limit: int) -> list[Any] | None:
        params = {
            "search_terms": query,
            "search_simple": 1,
            "action": "process",
            "json": 1,
            "page_size": limit,
            "lc": "de",
            "sort_by": "unique_scans_n",
            "fields": FIELDS,
        }
        body = await get_json(self._client, LEGACY_SEARCH_URL, params)
        return body.get("products") if isinstance(body, dict) else None

    @staticmethod
    def _foods(products: list[Any] | None, limit: int, language: Language) -> list[SourceFood]:
        foods: list[SourceFood] = []
        for product in products or []:
            if not isinstance(product, dict):
                continue
            food = parse_product(product, language=language)
            if food is not None and "kcal" in food.nutrients:
                foods.append(food)
        return foods[:limit]

    async def by_barcode(self, barcode: str) -> SourceFood | None:
        """Look up one product by EAN/UPC."""
        body = await get_json(
            self._client, PRODUCT_URL.format(barcode=barcode), {"fields": FIELDS, "lc": "de"}, allow_404=True
        )
        if not isinstance(body, dict) or body.get("status") in (0, "failure"):
            return None
        product = body.get("product")
        if not isinstance(product, dict):
            return None
        return parse_product(product, barcode, await self._lang())


@adapter("foods.FoodSource", "open_food_facts", priority=10)
def open_food_facts(scope: Scope) -> OpenFoodFactsSource:
    """Build the adapter with the process-wide HTTP client."""
    return OpenFoodFactsSource(http_client(scope), scope)
