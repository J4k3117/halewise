# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``foods`` module: the only file other modules may import.

Ports change additively only (update the fake and the contract tests in the same commit).

Nutrients are stored per 100 g as a mapping ``code -> value`` in the unit of :data:`NUTRIENTS` (``kcal``, ``g``,
``mg`` or ``µg``). A missing code means *unknown*, not zero. ``carbs`` are the available carbohydrates (European
labelling, without fibre).
"""

from collections.abc import Mapping
from typing import Final, Literal, Protocol

from pydantic import Field

from halewise.contracts.base import ContractModel
from halewise.core.i18n import Language

type FoodOrigin = Literal["open_food_facts", "usda", "custom", "fake"]
"""Where a food's data comes from."""

type NutrientGroup = Literal["energy", "macro", "vitamin", "mineral", "other"]
"""Group of a nutrient (for the UI)."""

type NutrientValues = dict[str, float]
"""Nutrient code -> amount (unit from :data:`NUTRIENTS`); missing codes are unknown."""


class NutrientInfo(ContractModel):
    """One nutrient of the shared vocabulary."""

    code: str
    """Stable key, e.g. ``protein`` or ``vitamin_c``."""
    label: str
    """Name in the user's language, e.g. ``Vitamin C`` (:data:`NUTRIENTS` holds the German names, see
    :func:`nutrient_label` and :func:`nutrient_infos`)."""
    unit: Literal["kcal", "g", "mg", "µg"]
    group: NutrientGroup
    reference: float | None = None
    """DGE reference value per day for adults (men 25-51 years), ``None`` if there is none."""
    upper_limit: bool = False
    """Whether :attr:`reference` is a maximum (salt, sugar) instead of a target."""


def _n(
    code: str,
    label: str,
    unit: Literal["kcal", "g", "mg", "µg"],
    group: NutrientGroup,
    reference: float | None = None,
    *,
    upper_limit: bool = False,
) -> NutrientInfo:
    return NutrientInfo(
        code=code, label=label, unit=unit, group=group, reference=reference, upper_limit=upper_limit
    )


NUTRIENTS: Final[tuple[NutrientInfo, ...]] = (
    # Energy and macronutrients (targets come from the user's budget, not from here)
    _n("kcal", "Energie", "kcal", "energy"),
    _n("protein", "Protein", "g", "macro"),
    _n("fat", "Fett", "g", "macro"),
    _n("saturated_fat", "davon gesättigte Fettsäuren", "g", "macro"),
    _n("carbs", "Kohlenhydrate", "g", "macro"),
    _n("sugar", "davon Zucker", "g", "macro", 50, upper_limit=True),
    _n("fiber", "Ballaststoffe", "g", "macro", 30),
    _n("salt", "Salz", "g", "macro", 6, upper_limit=True),
    # Vitamins (DGE reference values, adults)
    _n("vitamin_a", "Vitamin A", "µg", "vitamin", 850),
    _n("vitamin_d", "Vitamin D", "µg", "vitamin", 20),
    _n("vitamin_e", "Vitamin E", "mg", "vitamin", 14),
    _n("vitamin_k", "Vitamin K", "µg", "vitamin", 70),
    _n("vitamin_c", "Vitamin C", "mg", "vitamin", 110),
    _n("vitamin_b1", "Vitamin B1 (Thiamin)", "mg", "vitamin", 1.2),
    _n("vitamin_b2", "Vitamin B2 (Riboflavin)", "mg", "vitamin", 1.4),
    _n("vitamin_b3", "Niacin", "mg", "vitamin", 16),
    _n("vitamin_b5", "Pantothensäure", "mg", "vitamin", 5),
    _n("vitamin_b6", "Vitamin B6", "mg", "vitamin", 1.6),
    _n("vitamin_b7", "Biotin", "µg", "vitamin", 40),
    _n("vitamin_b9", "Folat", "µg", "vitamin", 300),
    _n("vitamin_b12", "Vitamin B12", "µg", "vitamin", 4),
    # Minerals and trace elements
    _n("calcium", "Calcium", "mg", "mineral", 1000),
    _n("magnesium", "Magnesium", "mg", "mineral", 350),
    _n("iron", "Eisen", "mg", "mineral", 11),
    _n("zinc", "Zink", "mg", "mineral", 14),
    _n("potassium", "Kalium", "mg", "mineral", 4000),
    _n("sodium", "Natrium", "mg", "mineral", 1500),
    _n("phosphorus", "Phosphor", "mg", "mineral", 700),
    _n("iodine", "Jod", "µg", "mineral", 200),
    _n("selenium", "Selen", "µg", "mineral", 70),
    _n("copper", "Kupfer", "mg", "mineral", 1.5),
    _n("manganese", "Mangan", "mg", "mineral", 3.5),
    # Other
    _n("cholesterol", "Cholesterin", "mg", "other"),
)
"""The nutrient vocabulary every source maps to (order = display order)."""

NUTRIENT_LABELS_EN: Final[Mapping[str, str]] = {
    "kcal": "Energy",
    "protein": "Protein",
    "fat": "Fat",
    "saturated_fat": "of which saturated fat",
    "carbs": "Carbohydrates",
    "sugar": "of which sugars",
    "fiber": "Fibre",
    "salt": "Salt",
    "vitamin_a": "Vitamin A",
    "vitamin_d": "Vitamin D",
    "vitamin_e": "Vitamin E",
    "vitamin_k": "Vitamin K",
    "vitamin_c": "Vitamin C",
    "vitamin_b1": "Vitamin B1 (thiamine)",
    "vitamin_b2": "Vitamin B2 (riboflavin)",
    "vitamin_b3": "Niacin",
    "vitamin_b5": "Pantothenic acid",
    "vitamin_b6": "Vitamin B6",
    "vitamin_b7": "Biotin",
    "vitamin_b9": "Folate",
    "vitamin_b12": "Vitamin B12",
    "calcium": "Calcium",
    "magnesium": "Magnesium",
    "iron": "Iron",
    "zinc": "Zinc",
    "potassium": "Potassium",
    "sodium": "Sodium",
    "phosphorus": "Phosphorus",
    "iodine": "Iodine",
    "selenium": "Selenium",
    "copper": "Copper",
    "manganese": "Manganese",
    "cholesterol": "Cholesterol",
}
"""English names of the nutrients (the German ones are the labels in :data:`NUTRIENTS`)."""

_LABELS_DE: Final[dict[str, str]] = {info.code: info.label for info in NUTRIENTS}


def nutrient_label(code: str, language: Language) -> str:
    """Return the name of the nutrient ``code`` in ``language`` (the code itself if it is unknown)."""
    if language == "de":
        return _LABELS_DE.get(code, code)
    return NUTRIENT_LABELS_EN.get(code, code)


def nutrient_infos(language: Language) -> list[NutrientInfo]:
    """Return the nutrient vocabulary with names in ``language`` (order = display order)."""
    return [info.model_copy(update={"label": nutrient_label(info.code, language)}) for info in NUTRIENTS]


NUTRIENT_CODES: Final[frozenset[str]] = frozenset(info.code for info in NUTRIENTS)
"""All valid nutrient codes."""

MACROS: Final[tuple[str, ...]] = ("kcal", "protein", "fat", "carbs")
"""Codes the budget covers."""

SALT_PER_SODIUM: Final = 2.5
"""Grams of salt per gram of sodium (EU labelling rule)."""


def complete_nutrients(values: Mapping[str, float | None]) -> NutrientValues:
    """Return the known values of the vocabulary, deriving salt from sodium (and vice versa) if one is missing.

    Args:
        values: Code -> amount; unknown codes and ``None``/negative values are dropped.

    Returns:
        A new mapping with rounded values.
    """
    result = {
        code: round(float(value), 4)
        for code, value in values.items()
        if code in NUTRIENT_CODES and value is not None and value >= 0
    }
    if "salt" not in result and "sodium" in result:
        result["salt"] = round(result["sodium"] * SALT_PER_SODIUM / 1000, 4)
    if "sodium" not in result and "salt" in result:
        result["sodium"] = round(result["salt"] / SALT_PER_SODIUM * 1000, 4)
    return result


def scale_nutrients(per_100g: Mapping[str, float], grams: float) -> NutrientValues:
    """Return the nutrients of ``grams`` of a food given its values per 100 g (rounded to 0.001)."""
    factor = grams / 100
    return {code: round(value * factor, 3) for code, value in per_100g.items()}


def add_nutrients(*parts: Mapping[str, float]) -> NutrientValues:
    """Sum nutrient mappings (a code known in any part counts; unknown stays absent)."""
    total: dict[str, float] = {}
    for part in parts:
        for code, value in part.items():
            total[code] = total.get(code, 0.0) + value
    return {code: round(value, 3) for code, value in total.items()}


class Serving(ContractModel):
    """A named portion of a food, e.g. ``1 Becher`` = 150 g."""

    label: str = Field(min_length=1, max_length=80)
    grams: float = Field(gt=0, le=5000)


class SourceFood(ContractModel):
    """A food as delivered by a :class:`FoodSource` (not stored yet)."""

    source: FoodOrigin
    source_id: str = Field(min_length=1, max_length=64)
    """ID in the source (EAN for Open Food Facts, FDC ID for USDA)."""
    barcode: str | None = None
    name: str = Field(min_length=1, max_length=200)
    brand: str | None = None
    nutrients: NutrientValues = Field(default_factory=dict)
    """Per 100 g."""
    servings: list[Serving] = Field(default_factory=list)
    image_url: str | None = None
    source_url: str | None = None
    """Web page the values were taken from (custom foods looked up online)."""


class Food(SourceFood):
    """A stored food (cached from a source or created by the user)."""

    id: str


class FoodIn(ContractModel):
    """A custom food created or edited by the user."""

    name: str = Field(min_length=1, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
    barcode: str | None = Field(default=None, pattern=r"^\d{8,14}$")
    nutrients: NutrientValues = Field(default_factory=dict)
    """Per 100 g; at least ``kcal`` is required."""
    servings: list[Serving] = Field(default_factory=list, max_length=10)
    source_url: str | None = Field(default=None, max_length=500, pattern=r"^https?://\S+$")
    """Web page the values were taken from (e.g. the manufacturer's product page)."""


class FoodSourceError(Exception):
    """A source could not be reached or answered with garbage."""


class FoodSource(Protocol):
    """Port ``foods.FoodSource``: an external food database.

    Adapters are built with ``factory(scope)`` (they may read the module options and share the HTTP client of
    the runtime). Errors are raised as :class:`FoodSourceError`.
    """

    async def search(self, query: str, limit: int = 20) -> list[SourceFood]:
        """Return foods matching ``query`` (best first)."""
        ...

    async def by_barcode(self, barcode: str) -> SourceFood | None:
        """Return the product with this EAN/UPC, ``None`` if the source does not know it."""
        ...


class FoodService(Protocol):
    """Search foods, look up barcodes and nutrient values; custom foods."""

    async def search(self, query: str, *, limit: int = 20, online: bool = True) -> list[Food]:
        """Search the local cache first, then the sources (``online``); results are cached.

        Returns:
            Foods, best match first (custom foods win ties).
        """
        ...

    async def by_barcode(self, barcode: str) -> Food:
        """Return the food with this barcode (local cache, then the sources).

        Raises:
            NotFoundError: If no source knows the barcode.
        """
        ...

    async def get(self, food_id: str) -> Food:
        """Return a stored food.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def get_many(self, food_ids: list[str]) -> list[Food]:
        """Return the stored foods with these IDs in the given order (missing ones are skipped)."""
        ...

    async def create(self, data: FoodIn) -> Food:
        """Store a custom food."""
        ...

    async def update(self, food_id: str, data: FoodIn) -> Food:
        """Replace a custom food.

        Raises:
            NotFoundError: If it does not exist.
            ConflictError: If it is not a custom food.
        """
        ...

    async def delete(self, food_id: str) -> None:
        """Delete a custom food (diary entries keep their snapshot).

        Raises:
            NotFoundError: If it does not exist.
            ConflictError: If it is not a custom food.
        """
        ...
