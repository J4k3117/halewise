# SPDX-License-Identifier: AGPL-3.0-only

"""Assistant tools of the ``nutrition`` module (names ``nutrition_<verb>``, see ``halewise.core.tools``)."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Self

from pydantic import BaseModel, Field, ValidationError, model_validator

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.i18n import Language, Text, tr
from halewise.core.runtime import Scope
from halewise.core.tools import ToolSpec
from halewise.modules.foods.ports import Food, FoodService
from halewise.modules.nutrition.ports import (
    MAX_AMOUNT_G,
    Budget,
    BudgetUpdate,
    CompositeEntryIn,
    DiaryEntry,
    EntryIn,
    IngredientIn,
    LogMealIn,
    Meal,
    MealItemIn,
    NutritionService,
    SavedMeal,
    SavedMealIn,
)

LINK = "/nutrition"


class AddEntryArgs(BaseModel):
    """Arguments of ``nutrition_add_entry``."""

    food_id: str | None = Field(default=None, description="ID from foods_search; preferred over 'food'.")
    food: str | None = Field(
        default=None,
        max_length=100,
        description="What was eaten, e.g. 'Skyr'; the best search match is used.",
    )
    amount_g: float | None = Field(default=None, gt=0, le=MAX_AMOUNT_G, description="Amount in grams.")
    servings: float | None = Field(
        default=None, gt=0, le=100, description="Number of servings instead of grams."
    )
    serving: str | None = Field(
        default=None, description="Serving name as listed by foods_search, e.g. '1 pot' (default: the first)."
    )
    meal: Meal | None = Field(default=None, description="Meal (default: from the time of day).")
    day: date | None = Field(default=None, description="Diary day (default: today).")

    @model_validator(mode="after")
    def _food_given(self) -> Self:
        if not self.food_id and not (self.food and self.food.strip()):
            raise ValueError("give food_id or food")
        return self


class IngredientArgs(BaseModel):
    """An ingredient for ``nutrition_add_composite_entry``."""

    food_id: str | None = Field(
        default=None,
        description="ID from foods_search; without 'nutrients' its values come from the database.",
    )
    name: str | None = Field(
        default=None,
        max_length=200,
        description="Name in the user's language, e.g. 'Buttercream' (required without food_id).",
    )
    amount_g: float = Field(gt=0, le=MAX_AMOUNT_G, description="Grams (estimated if not known).")
    nutrients: dict[str, float] | None = Field(
        default=None,
        description=(
            "Estimated nutrients for amount_g (codes as in foods_search, at least kcal, e.g. "
            "{'kcal': 180, 'protein': 1, 'fat': 14, 'carbs': 12}); required without food_id."
        ),
    )
    estimated: bool | None = Field(
        default=None, description="Mark as estimate (default: true without food_id, false with one)."
    )


class AddCompositeEntryArgs(BaseModel):
    """Arguments of ``nutrition_add_composite_entry``."""

    name: str | None = Field(
        default=None,
        max_length=200,
        description=(
            "Name of the dish in the user's language, e.g. 'Slice of Black Forest gateau' (required for several "
            "ingredients)."
        ),
    )
    ingredients: list[IngredientArgs] = Field(min_length=1, max_length=50, description="Parts of the dish.")
    meal: Meal | None = Field(default=None, description="Meal (default: from the time of day).")
    day: date | None = Field(default=None, description="Diary day (default: today).")


class DeleteEntryArgs(BaseModel):
    """Arguments of ``nutrition_delete_entry``."""

    entry_id: str = Field(description="ID returned by nutrition_add_entry.")


class LogMealArgs(BaseModel):
    """Arguments of ``nutrition_log_meal``."""

    meal_id: str | None = Field(
        default=None, description="ID from nutrition_list_meals; preferred over 'name'."
    )
    name: str | None = Field(
        default=None, max_length=100, description="Name of the saved meal, e.g. 'Night Oats'."
    )
    portions: float = Field(default=1.0, gt=0, le=20, description="Portions (1 = the whole recipe).")
    meal: Meal | None = Field(default=None, description="Meal slot (default: from the time of day).")
    day: date | None = Field(default=None, description="Diary day (default: today).")

    @model_validator(mode="after")
    def _meal_given(self) -> Self:
        if not self.meal_id and not (self.name and self.name.strip()):
            raise ValueError("give meal_id or name")
        return self


class MealItemArgs(BaseModel):
    """An ingredient for ``nutrition_create_meal``."""

    food_id: str = Field(description="ID from foods_search.")
    amount_g: float = Field(gt=0, le=MAX_AMOUNT_G, description="Grams in one portion (the whole recipe).")


class CreateMealArgs(BaseModel):
    """Arguments of ``nutrition_create_meal``."""

    name: str = Field(min_length=1, max_length=100, description="Name of the meal, e.g. 'Night Oats'.")
    items: list[MealItemArgs] = Field(min_length=1, max_length=50, description="Ingredients with grams.")


class DeleteMealArgs(BaseModel):
    """Arguments of ``nutrition_delete_meal``."""

    meal_id: str = Field(description="ID of the saved meal.")


class ListMealsArgs(BaseModel):
    """Arguments of ``nutrition_list_meals`` (none)."""


class GetDayArgs(BaseModel):
    """Arguments of ``nutrition_get_day``."""

    day: date | None = Field(default=None, description="Diary day (default: today).")


class SetBudgetArgs(BaseModel):
    """Arguments of ``nutrition_set_budget`` (omitted values stay)."""

    kcal: float | None = Field(default=None, ge=0, le=20000, description="Daily energy budget in kcal.")
    protein: float | None = Field(default=None, ge=0, le=1000, description="Protein in g per day.")
    fat: float | None = Field(default=None, ge=0, le=1000, description="Fat in g per day.")
    carbs: float | None = Field(default=None, ge=0, le=2000, description="Carbohydrates in g per day.")


def fmt(value: float, language: Language, decimals: int = 0) -> str:
    """Number rounded half up, trailing zeros dropped: ``1,234`` / ``12.5`` (English), ``1.234`` / ``12,5`` (German).

    Args:
        value: The number.
        language: Language whose separators are used.
        decimals: Most decimals shown.

    Returns:
        The formatted number.
    """
    rounded = Decimal(str(value)).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    text = f"{rounded:,.{decimals}f}"
    if decimals and "." in text:
        text = text.rstrip("0").rstrip(".")
    if language == "de":
        text = text.replace(",", "_").replace(".", ",").replace("_", ".")
    return text


def amount_text(entry: DiaryEntry, language: Language) -> str:
    """``200 g`` or ``1 pot (150 g)`` (numbers in ``language``)."""
    grams = f"{fmt(entry.amount_g, language, 1)} g"
    if entry.serving_label and entry.servings:
        count = "" if entry.servings == 1 else f"{fmt(entry.servings, language, 2)} × "
        return f"{count}{entry.serving_label} ({grams})"
    return grams


def _logged(entry: DiaryEntry, language: Language) -> str:
    """``Logged: 200 g Skyr`` / ``Eingetragen: 200 g Skyr``."""
    return tr(language, "Logged", "Eingetragen") + f": {amount_text(entry, language)} {entry.food_name}"


def _entry_data(entry: DiaryEntry) -> dict[str, Any]:
    n = entry.nutrients
    return {
        "entryId": entry.id,
        "day": entry.day.isoformat(),
        "meal": entry.meal,
        "foodId": entry.food_id,
        "foodName": entry.food_name,
        "amountG": entry.amount_g,
        "estimated": entry.estimated,
        **{code: round(n[code], 1) for code in ("kcal", "protein", "fat", "carbs") if code in n},
    }


def _restore_composite(entry: DiaryEntry) -> ToolCall:
    """A ``nutrition_add_composite_entry`` call that logs the deleted entry again (same snapshot)."""
    if entry.ingredients:
        ingredients = [
            {
                "food_id": item.food_id,
                "name": item.food_name,
                "amount_g": item.amount_g,
                "nutrients": item.nutrients,
                "estimated": item.estimated,
            }
            for item in entry.ingredients
        ]
        name: str | None = entry.food_name
    else:
        ingredients = [
            {
                "food_id": entry.food_id,
                "name": entry.food_name,
                "amount_g": entry.amount_g,
                "nutrients": entry.nutrients,
                "estimated": entry.estimated,
            }
        ]
        name = None
    arguments: dict[str, Any] = {"ingredients": ingredients, "meal": entry.meal, "day": entry.day.isoformat()}
    if name is not None:
        arguments["name"] = name
    return ToolCall(name="nutrition_add_composite_entry", arguments=arguments)


async def _find_food(scope: Scope, args: AddEntryArgs) -> tuple[Food, list[Food]]:
    foods = scope.service(FoodService)
    if args.food_id:
        return await foods.get(args.food_id), []
    query = (args.food or "").strip()
    matches = await foods.search(query, limit=5)
    if not matches:
        raise NotFoundError(
            Text(f'No food found for "{query}".', f"Kein Lebensmittel gefunden für „{query}“.")
        )
    return matches[0], matches[1:]


async def add_entry(scope: Scope, args: AddEntryArgs) -> ToolResult:
    """Log what the user ate (searches the food database if only a name is given)."""
    food, alternatives = await _find_food(scope, args)
    amount_g, servings = args.amount_g, args.servings
    if amount_g is None and servings is None:
        if food.servings:
            servings = 1
        else:
            amount_g = 100
    entry = await scope.service(NutritionService).add_entry(
        EntryIn(
            food_id=food.id,
            day=args.day,
            meal=args.meal,
            amount_g=amount_g if servings is None else None,
            servings=servings,
            serving_label=args.serving,
        )
    )
    lang = await scope.language()
    n = entry.nutrients
    summary = _logged(entry, lang)
    if "kcal" in n:
        summary += f" – {fmt(n['kcal'], lang)} kcal"
        if "protein" in n:
            summary += f", {fmt(n['protein'], lang)} g P"
    data = _entry_data(entry)
    if alternatives:
        data["alternatives"] = [
            {"foodId": item.id, "name": item.name, "brand": item.brand} for item in alternatives
        ]
    return ToolResult(
        summary=summary,
        data=data,
        undo=ToolCall(name="nutrition_delete_entry", arguments={"entry_id": entry.id}),
        link=LINK,
    )


async def add_composite_entry(scope: Scope, args: AddCompositeEntryArgs) -> ToolResult:
    """Log a dish (or a single food) that is not in the food database from stored foods and estimates."""
    try:
        data_in = CompositeEntryIn(
            name=args.name,
            ingredients=[IngredientIn(**item.model_dump()) for item in args.ingredients],
            day=args.day,
            meal=args.meal,
        )
    except ValidationError as exc:
        problems = "; ".join(str(error["msg"]) for error in exc.errors())
        raise ValidationFailedError(
            Text(f"Invalid ingredients: {problems}", f"Ungültige Zutaten: {problems}")
        ) from exc
    entry = await scope.service(NutritionService).add_composite_entry(data_in)
    lang = await scope.language()
    n = entry.nutrients
    summary = _logged(entry, lang)
    if entry.estimated:
        summary += tr(lang, " (estimated)", " (geschätzt)")
    if "kcal" in n:
        summary += f" – {fmt(n['kcal'], lang)} kcal"
    data = _entry_data(entry)
    if entry.ingredients:
        data["ingredients"] = [
            {
                "foodId": item.food_id,
                "name": item.food_name,
                "amountG": item.amount_g,
                "estimated": item.estimated,
            }
            for item in entry.ingredients
        ]
    return ToolResult(
        summary=summary,
        data=data,
        undo=ToolCall(name="nutrition_delete_entry", arguments={"entry_id": entry.id}),
        link=LINK,
    )


async def delete_entry(scope: Scope, args: DeleteEntryArgs) -> ToolResult:
    """Delete a diary entry (the undo of ``nutrition_add_entry``, ``nutrition_log_meal`` and composites)."""
    entry = await scope.service(NutritionService).delete_entry(args.entry_id)
    lang = await scope.language()
    summary = tr(lang, "Deleted", "Gelöscht") + f": {amount_text(entry, lang)} {entry.food_name}"
    if entry.saved_meal_id is not None and entry.servings:  # a logged saved meal: logging it again
        undo = ToolCall(
            name="nutrition_log_meal",
            arguments={
                "meal_id": entry.saved_meal_id,
                "portions": entry.servings,
                "meal": entry.meal,
                "day": entry.day.isoformat(),
            },
        )
        return ToolResult(summary=summary, data=_entry_data(entry), undo=undo, link=LINK)
    if entry.food_id is None or entry.ingredients or entry.estimated:  # a dish or an estimate: same snapshot
        return ToolResult(summary=summary, data=_entry_data(entry), undo=_restore_composite(entry), link=LINK)
    restore: dict[str, Any] = {"food_id": entry.food_id, "meal": entry.meal, "day": entry.day.isoformat()}
    if entry.servings and entry.serving_label:
        restore |= {"servings": entry.servings, "serving": entry.serving_label}
    else:
        restore["amount_g"] = entry.amount_g
    return ToolResult(
        summary=summary,
        data=_entry_data(entry),
        undo=ToolCall(name="nutrition_add_entry", arguments=restore),
        link=LINK,
    )


def _meal_data(meal: SavedMeal) -> dict[str, Any]:
    n = meal.nutrients
    return {
        "mealId": meal.id,
        "name": meal.name,
        "totalG": meal.total_g,
        "items": [
            {"foodId": item.food_id, "name": item.food_name, "amountG": item.amount_g} for item in meal.items
        ],
        **{code: round(n[code], 1) for code in ("kcal", "protein", "fat", "carbs") if code in n},
    }


async def list_meals(scope: Scope, _args: ListMealsArgs) -> ToolResult:
    """Report the saved meals with their ingredients and kcal per portion."""
    meals = await scope.service(NutritionService).list_meals()
    lang = await scope.language()
    names = ", ".join(meal.name for meal in meals) or tr(lang, "none", "keine")
    return ToolResult(
        summary=tr(lang, "Saved meals", "Gespeicherte Mahlzeiten") + f": {names}",
        data={"meals": [_meal_data(meal) for meal in meals]},
        link=LINK,
    )


async def log_meal(scope: Scope, args: LogMealArgs) -> ToolResult:
    """Log a saved meal (by ID or name) in portions."""
    service = scope.service(NutritionService)
    meal_id = args.meal_id
    if meal_id is None:
        wanted = (args.name or "").casefold().strip()
        meals = await service.list_meals()
        found = next((meal for meal in meals if meal.name.casefold() == wanted), None) or next(
            (meal for meal in meals if wanted in meal.name.casefold()), None
        )
        if found is None:
            raise NotFoundError(
                Text(f'No saved meal "{args.name}".', f"Keine gespeicherte Mahlzeit „{args.name}“.")
            )
        meal_id = found.id
    entry = await service.log_meal(meal_id, LogMealIn(portions=args.portions, day=args.day, meal=args.meal))
    lang = await scope.language()
    kcal = entry.nutrients.get("kcal")
    summary = _logged(entry, lang) + (f" – {fmt(kcal, lang)} kcal" if kcal else "")
    return ToolResult(
        summary=summary,
        data=_entry_data(entry),
        undo=ToolCall(name="nutrition_delete_entry", arguments={"entry_id": entry.id}),
        link=LINK,
    )


async def create_meal(scope: Scope, args: CreateMealArgs) -> ToolResult:
    """Save a meal from foods and grams."""
    meal = await scope.service(NutritionService).create_meal(
        SavedMealIn(
            name=args.name,
            items=[MealItemIn(food_id=item.food_id, amount_g=item.amount_g) for item in args.items],
        )
    )
    lang = await scope.language()
    kcal = meal.nutrients.get("kcal")
    summary = tr(lang, f'Meal "{meal.name}" saved', f"Mahlzeit „{meal.name}“ gespeichert")
    if kcal:
        summary += f" – {fmt(kcal, lang)} kcal " + tr(lang, "per portion", "pro Portion")
    return ToolResult(
        summary=summary,
        data=_meal_data(meal),
        undo=ToolCall(name="nutrition_delete_meal", arguments={"meal_id": meal.id}),
        link=LINK,
    )


async def delete_meal(scope: Scope, args: DeleteMealArgs) -> ToolResult:
    """Delete a saved meal (the undo of ``nutrition_create_meal``)."""
    meal = await scope.service(NutritionService).delete_meal(args.meal_id)
    summary = tr(await scope.language(), f'Meal "{meal.name}" deleted', f"Mahlzeit „{meal.name}“ gelöscht")
    return ToolResult(summary=summary, data=_meal_data(meal), link=LINK)


async def get_day(scope: Scope, args: GetDayArgs) -> ToolResult:
    """Report the entries and totals of a day."""
    day = args.day or scope.today()
    summary = await scope.service(NutritionService).get_day(day)
    lang = await scope.language()
    t = summary.totals
    if day == scope.today():
        label = tr(lang, "Today", "Heute")
    else:
        label = day.strftime("%d.%m.%Y") if lang == "de" else day.isoformat()
    kcal = f"{fmt(t.get('kcal', 0), lang)} {tr(lang, 'of', 'von')} {fmt(summary.budget.kcal, lang)} kcal"
    macros = _macros_text(t.get("protein", 0), t.get("carbs", 0), t.get("fat", 0), lang)
    return ToolResult(summary=f"{label}: {kcal}, {macros}", data=summary.model_dump(mode="json"), link=LINK)


def _macros_text(protein: float, carbs: float, fat: float, language: Language) -> str:
    """``120 g protein, 200 g carbs, 60 g fat`` / ``120 g Protein, 200 g KH, 60 g Fett``."""
    return tr(
        language,
        f"{fmt(protein, language)} g protein, {fmt(carbs, language)} g carbs, {fmt(fat, language)} g fat",
        f"{fmt(protein, language)} g Protein, {fmt(carbs, language)} g KH, {fmt(fat, language)} g Fett",
    )


def _budget_text(budget: Budget, language: Language) -> str:
    macros = _macros_text(budget.protein, budget.carbs, budget.fat, language)
    return f"Budget: {fmt(budget.kcal, language)} kcal, {macros}"


async def set_budget(scope: Scope, args: SetBudgetArgs) -> ToolResult:
    """Change the daily budget; the undo restores the previous one."""
    service = scope.service(NutritionService)
    previous = await service.get_budget()
    budget = await service.set_budget(BudgetUpdate(**args.model_dump()))
    return ToolResult(
        summary=_budget_text(budget, await scope.language()),
        data=budget.model_dump(mode="json"),
        undo=ToolCall(
            name="nutrition_set_budget", arguments=previous.model_dump(mode="json", by_alias=False)
        ),
        link=LINK,
    )


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="nutrition_add_entry",
        description=(
            "Log food the user ate in the diary. Give food_id (from foods_search) or a food name (best match is "
            "used) and an amount in grams or servings; meal and day default to now."
        ),
        input_model=AddEntryArgs,
        handler=add_entry,
        mutates=True,
    ),
    ToolSpec(
        name="nutrition_add_composite_entry",
        description=(
            "Log a dish that is not in the food database as one diary entry, e.g. a meal estimated from a photo. "
            "Each ingredient is a stored food (food_id from foods_search, grams) or an estimate (name, grams, "
            "nutrients for those grams, at least kcal). Several ingredients need a dish name; the user can later "
            "split the entry. Estimates are marked as such. Meal and day default to now."
        ),
        input_model=AddCompositeEntryArgs,
        handler=add_composite_entry,
        mutates=True,
    ),
    ToolSpec(
        name="nutrition_delete_entry",
        description="Delete a food diary entry by its ID.",
        input_model=DeleteEntryArgs,
        handler=delete_entry,
        mutates=True,
    ),
    ToolSpec(
        name="nutrition_get_day",
        description="Get the food diary of a day: entries per meal, kcal/macro/micronutrient totals and budget.",
        input_model=GetDayArgs,
        handler=get_day,
    ),
    ToolSpec(
        name="nutrition_set_budget",
        description="Set the daily budget for kcal, protein, fat and carbs (omitted values stay).",
        input_model=SetBudgetArgs,
        handler=set_budget,
        mutates=True,
    ),
    ToolSpec(
        name="nutrition_list_meals",
        description="List the user's saved meals (e.g. 'Night Oats') with ingredients and kcal per portion.",
        input_model=ListMealsArgs,
        handler=list_meals,
    ),
    ToolSpec(
        name="nutrition_log_meal",
        description=(
            "Log a saved meal in the diary as one entry: meal_id (from nutrition_list_meals) or its name, and "
            "portions (1 = the whole recipe); meal and day default to now."
        ),
        input_model=LogMealArgs,
        handler=log_meal,
        mutates=True,
    ),
    ToolSpec(
        name="nutrition_create_meal",
        description="Save a meal (recipe) from foods (IDs from foods_search) with grams for one portion.",
        input_model=CreateMealArgs,
        handler=create_meal,
        mutates=True,
    ),
    ToolSpec(
        name="nutrition_delete_meal",
        description="Delete a saved meal by its ID (logged diary entries stay).",
        input_model=DeleteMealArgs,
        handler=delete_meal,
        mutates=True,
    ),
)
