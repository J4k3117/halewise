# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``nutrition`` module: the only file other modules may import.

Ports change additively only (update the fake and the contract tests in the same commit).

A diary entry stores a snapshot of the food's name and of its nutrients *for the eaten amount*: later changes of
the food (or its deletion) do not change the diary. Entries and ingredients may also be *estimated* (e.g. from a
photo of a meal): then there is no food in the database, only a name, grams and nutrients (``estimated`` is set).
"""

from datetime import date, datetime
from typing import Annotated, Final, Literal, Protocol

from pydantic import Field, model_validator

from halewise.contracts.base import ContractModel
from halewise.modules.foods.ports import Food, NutrientValues

type Meal = Literal["breakfast", "lunch", "dinner", "snack"]
"""Meal of a diary entry."""

MEALS: Final[tuple[Meal, ...]] = ("breakfast", "lunch", "dinner", "snack")
"""Meals in display order."""

MAX_AMOUNT_G: Final = 5000.0
"""Largest amount of a single entry."""


class EntryIn(ContractModel):
    """A new diary entry: a stored food and an amount in grams *or* in servings."""

    food_id: str
    day: date | None = None
    """Diary day (default: today)."""
    meal: Meal | None = None
    """Meal (default: from the time of day)."""
    amount_g: float | None = Field(default=None, gt=0, le=MAX_AMOUNT_G)
    """Eaten amount in grams."""
    servings: float | None = Field(default=None, gt=0, le=100)
    """Number of servings (instead of grams)."""
    serving_label: str | None = None
    """Which serving of the food (default: its first one)."""

    @model_validator(mode="after")
    def _one_amount(self) -> "EntryIn":
        if (self.amount_g is None) == (self.servings is None):
            raise ValueError("give either amountG or servings")
        return self


class EntryUpdate(ContractModel):
    """Changes of an entry (omitted fields stay)."""

    amount_g: float | None = Field(default=None, gt=0, le=MAX_AMOUNT_G)
    """New amount; the nutrient snapshot (and every ingredient) is scaled with it."""
    ingredient_amounts: list[Annotated[float, Field(gt=0, le=MAX_AMOUNT_G)]] | None = Field(
        default=None, min_length=1, max_length=50
    )
    """New grams of each ingredient (same order as ``ingredients``); each one's nutrients are scaled and the
    entry's amount and nutrients become their sum. Not together with ``amount_g``."""
    meal: Meal | None = None
    day: date | None = None

    @model_validator(mode="after")
    def _one_amount(self) -> "EntryUpdate":
        if self.amount_g is not None and self.ingredient_amounts is not None:
            raise ValueError("give either amountG or ingredientAmounts")
        return self


class Ingredient(ContractModel):
    """One ingredient of a saved meal or of a logged meal entry: the food, its grams and their nutrients.

    An estimated ingredient (e.g. "Buttercreme, ca. 40 g") has no ``food_id``; name and nutrients are estimates.
    """

    food_id: str | None = None
    """The stored food; ``None`` for an ingredient that is not in the food database."""
    food_name: str
    food_brand: str | None = None
    amount_g: float
    nutrients: NutrientValues
    """Nutrients of ``amount_g`` (snapshot)."""
    estimated: bool = False
    """Grams and nutrients are an estimate (e.g. from a photo), not weighed or taken from the database."""


class IngredientIn(ContractModel):
    """One ingredient of a new composite entry: a stored food *or* an estimate with name and nutrients.

    * Stored food: give ``food_id`` (and the grams); name and nutrients come from the food database.
    * Estimate: give ``name`` and ``nutrients`` for ``amount_g`` (at least ``kcal``); ``food_id`` may still name
      the food it resembles. Given nutrients are taken as they are (no database lookup).
    """

    food_id: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    """Name of the ingredient (required without ``food_id``)."""
    brand: str | None = Field(default=None, max_length=200)
    amount_g: float = Field(gt=0, le=MAX_AMOUNT_G)
    nutrients: NutrientValues | None = None
    """Nutrients of ``amount_g`` (required without ``food_id``; unknown codes are dropped)."""
    estimated: bool | None = None
    """Mark as estimate (default: ``True`` without ``food_id``, ``False`` with one)."""

    @model_validator(mode="after")
    def _food_or_estimate(self) -> "IngredientIn":
        if self.nutrients is not None and "kcal" not in self.nutrients:
            raise ValueError("nutrients need at least kcal")
        if self.food_id is None and (self.name is None or self.nutrients is None):
            raise ValueError("give foodId or name and nutrients")
        if self.nutrients is not None and self.name is None:
            raise ValueError("give a name together with nutrients")
        return self


class CompositeEntryIn(ContractModel):
    """A new diary entry made of ingredients (e.g. a meal estimated from a photo).

    With several ingredients it becomes one entry that lists them (it can be split with "explode"); with a single
    ingredient it becomes a plain entry of that ingredient.
    """

    name: str | None = Field(default=None, min_length=1, max_length=200)
    """Name of the dish, e.g. "Piece of cake" (required with several ingredients; default: the ingredient's)."""
    ingredients: list[IngredientIn] = Field(min_length=1, max_length=50)
    day: date | None = None
    """Diary day (default: today)."""
    meal: Meal | None = None
    """Meal (default: from the time of day)."""

    @model_validator(mode="after")
    def _named(self) -> "CompositeEntryIn":
        if len(self.ingredients) > 1 and self.name is None:
            raise ValueError("give a name for several ingredients")
        return self


class DiaryEntry(ContractModel):
    """A stored diary entry: a food, an estimate, or a dish (``food_id`` is ``None``, ``ingredients`` lists its parts).

    A dish is a logged saved meal (``saved_meal_id`` is set) or a composite entry (e.g. a photo estimate).
    """

    id: str
    day: date
    meal: Meal
    food_id: str | None = None
    """The logged food; ``None`` for a dish or an estimate that is not in the food database."""
    food_name: str
    """Name of the food (or the saved meal) when it was logged."""
    food_brand: str | None = None
    amount_g: float
    serving_label: str | None = None
    """Serving the user picked (display only; ``amount_g`` is authoritative)."""
    servings: float | None = None
    nutrients: NutrientValues
    """Nutrients of this amount (snapshot)."""
    saved_meal_id: str | None = None
    """The saved meal this entry was logged from."""
    ingredients: list[Ingredient] | None = None
    """Parts of a dish, scaled to this entry ("explode" turns them into single entries)."""
    estimated: bool = False
    """Amount and nutrients are (at least partly) estimated, e.g. from a photo."""
    created_at: datetime


class MealItemIn(ContractModel):
    """An ingredient of a saved meal: a stored food and its grams in one portion."""

    food_id: str
    amount_g: float = Field(gt=0, le=MAX_AMOUNT_G)


class SavedMealIn(ContractModel):
    """A new or changed saved meal; one portion is the whole recipe."""

    name: str = Field(min_length=1, max_length=100)
    items: list[MealItemIn] = Field(min_length=1, max_length=50)


class SavedMeal(ContractModel):
    """A saved meal with its ingredients (snapshot from saving) and the totals of one portion."""

    id: str
    name: str
    items: list[Ingredient]
    total_g: float
    nutrients: NutrientValues
    """Nutrients of one portion."""
    created_at: datetime


class LogMealIn(ContractModel):
    """Log a saved meal: how many portions, which day and meal."""

    portions: float = Field(default=1.0, gt=0, le=20)
    day: date | None = None
    meal: Meal | None = None


class MealFromDayIn(ContractModel):
    """Save the entries of one meal of a day (e.g. today's breakfast) as a saved meal."""

    day: date
    meal: Meal
    name: str = Field(min_length=1, max_length=100)


class Macros(ContractModel):
    """kcal and macros in grams (unconstrained, e.g. a remaining budget below zero)."""

    kcal: float
    protein: float
    fat: float
    carbs: float


class Budget(ContractModel):
    """Daily budget: kcal and macros in grams."""

    kcal: float = Field(ge=0, le=20000)
    protein: float = Field(ge=0, le=1000)
    fat: float = Field(ge=0, le=1000)
    carbs: float = Field(ge=0, le=2000)


DEFAULT_BUDGET: Final = Budget(kcal=2200, protein=150, fat=70, carbs=250)
"""Budget until the user sets one."""


class BudgetUpdate(ContractModel):
    """Changes of the budget (omitted fields stay)."""

    kcal: float | None = Field(default=None, ge=0, le=20000)
    protein: float | None = Field(default=None, ge=0, le=1000)
    fat: float | None = Field(default=None, ge=0, le=1000)
    carbs: float | None = Field(default=None, ge=0, le=2000)


class MealSummary(ContractModel):
    """Entries and totals of one meal."""

    meal: Meal
    entries: list[DiaryEntry]
    """Oldest first."""
    totals: NutrientValues


class DaySummary(ContractModel):
    """Everything about one diary day."""

    day: date
    meals: list[MealSummary]
    """All four meals in :data:`MEALS` order (also empty ones)."""
    totals: NutrientValues
    """Sum over all entries (a nutrient appears if any entry knows it)."""
    budget: Budget
    """Budget valid on that day (budget history)."""
    remaining: Macros
    """Budget minus totals (negative when over budget)."""


MAX_RANGE_DAYS: Final = 731
"""Longest range :meth:`NutritionService.get_range` returns (two years)."""


class DayTotals(ContractModel):
    """Totals of one diary day with the budget that was valid on that day (one item of a range)."""

    day: date
    entry_count: int
    """Number of entries (0 = nothing logged that day)."""
    totals: NutrientValues
    """Sum over all entries (kcal, macros and micros; a nutrient appears if any entry knows it)."""
    budget: Budget
    """Budget valid on that day (budget history)."""
    remaining: Macros
    """Budget minus totals (negative when over budget)."""


class CopyDayIn(ContractModel):
    """Copy the entries of one day to another (e.g. "Gestern kopieren")."""

    source_day: date
    target_day: date
    meal: Meal | None = None
    """Copy only this meal (default: all)."""


class FoodUsage(ContractModel):
    """A food the user logged before (for "Recent" and "Frequent")."""

    food: Food
    count: int
    """How often it was logged (in the window)."""
    last_amount_g: float
    last_serving_label: str | None = None
    last_servings: float | None = None
    last_day: date


class NutritionService(Protocol):
    """Diary entries, budget and daily totals."""

    async def add_entry(self, data: EntryIn) -> DiaryEntry:
        """Log a food and publish ``nutrition.diary_changed``.

        Raises:
            NotFoundError: If the food does not exist.
            ValidationFailedError: If servings are given but the food has none of that name.
        """
        ...

    async def add_composite_entry(self, data: CompositeEntryIn) -> DiaryEntry:
        """Log a dish made of stored foods and/or estimated ingredients and publish ``nutrition.diary_changed``.

        Several ingredients give one entry with ``ingredients`` (``food_id`` ``None``), one ingredient a plain
        entry. ``estimated`` is set if any ingredient is an estimate.

        Raises:
            NotFoundError: If a stored food (``food_id`` without nutrients) does not exist.
            ValidationFailedError: If the total amount is above :data:`MAX_AMOUNT_G`.
        """
        ...

    async def update_entry(self, entry_id: str, data: EntryUpdate) -> DiaryEntry:
        """Change amount (or the grams of single ingredients), meal or day of an entry.

        Raises:
            NotFoundError: If it does not exist.
            ValidationFailedError: If ``ingredient_amounts`` does not match the entry's ingredients.
        """
        ...

    async def delete_entry(self, entry_id: str) -> DiaryEntry:
        """Delete an entry and return what it was.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def get_day(self, day: date) -> DaySummary:
        """Return entries, totals, budget (valid on that day) and remaining budget of a day."""
        ...

    async def get_range(self, start: date, end: date) -> list[DayTotals]:
        """Return totals and the then valid budget for every day from ``start`` to ``end`` (inclusive).

        Days without entries are included (``entry_count`` 0). Uses a fixed number of queries, not one per day.

        Raises:
            ValidationFailedError: If ``end`` is before ``start`` or the range has more than
                :data:`MAX_RANGE_DAYS` days.
        """
        ...

    async def copy_day(self, data: CopyDayIn) -> list[DiaryEntry]:
        """Copy the entries of ``source_day`` to ``target_day`` (same meals) and return the new entries."""
        ...

    async def get_budget(self) -> Budget:
        """Return the budget valid today (defaults until set)."""
        ...

    async def set_budget(self, data: BudgetUpdate) -> Budget:
        """Change the budget from today on (earlier days keep theirs) and return the new one."""
        ...

    async def recent_foods(self, limit: int = 20) -> list[FoodUsage]:
        """Foods logged most recently, newest first."""
        ...

    async def frequent_foods(self, limit: int = 20, days: int = 90) -> list[FoodUsage]:
        """Foods logged most often in the last ``days`` days."""
        ...

    async def list_meals(self) -> list[SavedMeal]:
        """Return the saved meals, sorted by name."""
        ...

    async def get_meal(self, meal_id: str) -> SavedMeal:
        """Return one saved meal.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def create_meal(self, data: SavedMealIn) -> SavedMeal:
        """Save a meal (the foods' nutrients are copied now).

        Raises:
            NotFoundError: If a food does not exist.
        """
        ...

    async def update_meal(self, meal_id: str, data: SavedMealIn) -> SavedMeal:
        """Replace name and ingredients of a saved meal (already logged entries keep their snapshot)."""
        ...

    async def delete_meal(self, meal_id: str) -> SavedMeal:
        """Delete a saved meal and return what it was (logged entries stay)."""
        ...

    async def log_meal(self, meal_id: str, data: LogMealIn) -> DiaryEntry:
        """Log a saved meal as one entry (``portions`` × the recipe) and publish ``nutrition.diary_changed``."""
        ...

    async def explode_entry(self, entry_id: str) -> list[DiaryEntry]:
        """Replace a dish by single entries of its ingredients (same day and meal; estimates stay estimates).

        Raises:
            NotFoundError: If the entry does not exist.
            ValidationFailedError: If the entry is not a meal.
        """
        ...

    async def meal_from_day(self, data: MealFromDayIn) -> SavedMeal:
        """Save the entries of a day's meal as a saved meal (logged meals contribute their ingredients).

        Estimated parts that are not in the food database are left out (a saved meal is made of stored foods).

        Raises:
            ValidationFailedError: If that meal has no entries.
        """
        ...


# --------------------------------------------------------------------------------------------------
# Meal photos: estimate a dish from a photo, adjust it, then log it with add_composite_entry
# --------------------------------------------------------------------------------------------------
type Confidence = Literal["high", "medium", "low"]
"""How sure the model is about a component (mostly about its grams)."""

MAX_PHOTO_CHARS: Final = 12_000_000
"""Longest photo data URL accepted (an 8 MB image as base64 plus its header)."""

MAX_COMPONENTS: Final = 30
"""Most components of one photo estimate."""


class PhotoComponent(ContractModel):
    """One recognized part of a dish, e.g. "Buttercreme, ca. 40 g".

    With ``food_id`` it is a stored food (name and nutrients from the food database, only the grams are
    estimated); without one, name and nutrients are the model's estimate.
    """

    name: str
    brand: str | None = None
    amount_g: float
    nutrients: NutrientValues
    """Nutrients of ``amount_g`` (at least kcal and the macros)."""
    confidence: Confidence = "medium"
    food_id: str | None = None
    """Matching stored food (from the food search), if one was found."""


class PhotoEstimate(ContractModel):
    """What the model sees on a photo: the dish and its components (totals are their sum)."""

    name: str
    """Name of the dish, e.g. "Piece of cake"."""
    components: list[PhotoComponent]
    totals: NutrientValues
    """Sum over the components."""
    note: str | None = None
    """Short remark of the model (German), e.g. what it was unsure about."""
    model: str | None = None
    """Model that answered (``<kind>:<model>``)."""


class PhotoEstimateIn(ContractModel):
    """A photo of a meal (data URL from the camera, shrunk by the app) and an optional hint."""

    image: str = Field(min_length=1, max_length=MAX_PHOTO_CHARS)
    """JPEG, PNG or WebP as data URL (``data:image/jpeg;base64,…``)."""
    hint: str | None = Field(default=None, max_length=500)
    """What the photo does not show, e.g. "Die Creme ist Buttercreme"."""


class PhotoComponentIn(ContractModel):
    """A component as the user has it now (after changing grams, swapping or adding)."""

    name: str = Field(min_length=1, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
    amount_g: float = Field(gt=0, le=MAX_AMOUNT_G)
    nutrients: NutrientValues = Field(default_factory=dict)
    """Nutrients of ``amount_g``."""
    food_id: str | None = None
    """Stored food; it keeps its database values as long as the model keeps the component."""


class PhotoRefineIn(ContractModel):
    """Estimate again: the current components plus a hint (the photo is optional)."""

    name: str | None = Field(default=None, max_length=200)
    """Current name of the dish."""
    components: list[PhotoComponentIn] = Field(min_length=1, max_length=MAX_COMPONENTS)
    hint: str | None = Field(default=None, max_length=500)
    """What to change, e.g. "Die Creme ist Buttercreme"."""
    image: str | None = Field(default=None, min_length=1, max_length=MAX_PHOTO_CHARS)
    """The photo again (optional; helps the model)."""


class ComponentEstimateIn(ContractModel):
    """Estimate one ingredient from free text, e.g. "1 tbsp olive oil" (for "+ Ingredient")."""

    text: str = Field(min_length=1, max_length=200)
    amount_g: float | None = Field(default=None, gt=0, le=MAX_AMOUNT_G)
    """Grams, if known (otherwise the model estimates them from the text)."""


class MealPhotoService(Protocol):
    """Estimates dishes from photos with the configured language model (role ``coach``, needs image support).

    Nothing is stored: the app shows the estimate for review and logs it with
    :meth:`NutritionService.add_composite_entry`.
    """

    async def estimate(self, data: PhotoEstimateIn) -> PhotoEstimate:
        """Recognize the dish and its components; components are matched to stored foods where possible.

        Raises:
            ValidationFailedError: If the image is invalid or the model sees no food on it.
            LLMUnavailable: If no (image-capable) model is usable or it gives no valid answer.
        """
        ...

    async def refine(self, data: PhotoRefineIn) -> PhotoEstimate:
        """Estimate again from the current components and a hint (e.g. "Die Creme ist Buttercreme").

        Components with a stored food keep it (and its database values) when the model keeps them.

        Raises:
            ValidationFailedError: If the image is invalid or the model returns no components.
            LLMUnavailable: If no model is usable or it gives no valid answer.
        """
        ...

    async def estimate_component(self, data: ComponentEstimateIn) -> PhotoComponent:
        """Estimate grams (unless given) and nutrients of one ingredient described in free text.

        Raises:
            LLMUnavailable: If no model is usable or it gives no valid answer.
        """
        ...
