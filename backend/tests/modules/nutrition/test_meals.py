# SPDX-License-Identifier: AGPL-3.0-only

"""Saved meals: save, log in portions, explode, save from a day's meal."""

import uuid
from datetime import date

import pytest

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.runtime import Runtime, Scope
from halewise.modules.foods.ports import Food, FoodIn, FoodService
from halewise.modules.nutrition.ports import (
    CopyDayIn,
    EntryIn,
    EntryUpdate,
    LogMealIn,
    MealFromDayIn,
    MealItemIn,
    NutritionService,
    SavedMealIn,
)


async def _foods(scope: Scope) -> tuple[Food, Food]:
    """Two custom foods with unique names (other tests search the shared database by name)."""
    tag = uuid.uuid4().hex[:6]
    foods = scope.service(FoodService)
    oats = await foods.create(FoodIn(name=f"Mahlzeit-Flocken {tag}", nutrients={"kcal": 370, "protein": 13}))
    milk = await foods.create(FoodIn(name=f"Mahlzeit-Drink {tag}", nutrients={"kcal": 40, "protein": 3.5}))
    return oats, milk


async def test_log_a_saved_meal_in_portions_and_explode_it(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    oats, milk = await _foods(scope)
    meal = await service.create_meal(
        SavedMealIn(
            name="Night Oats",
            items=[MealItemIn(food_id=oats.id, amount_g=60), MealItemIn(food_id=milk.id, amount_g=200)],
        )
    )
    assert (meal.total_g, meal.nutrients["kcal"]) == (260, 60 * 3.7 + 200 * 0.4)

    entry = await service.log_meal(meal.id, LogMealIn(portions=1.5, meal="breakfast"))
    assert entry.food_id is None
    assert entry.saved_meal_id == meal.id
    assert (entry.food_name, entry.servings, entry.serving_label) == ("Night Oats", 1.5, "portion")
    assert entry.amount_g == 390
    assert entry.nutrients["kcal"] == pytest.approx(1.5 * (60 * 3.7 + 200 * 0.4))
    assert entry.ingredients is not None
    assert [(item.food_name, item.amount_g) for item in entry.ingredients] == [
        (oats.name, 90),
        (milk.name, 300),
    ]

    # a later change of the recipe does not change the logged entry
    await service.update_meal(
        meal.id, SavedMealIn(name="Night Oats", items=[MealItemIn(food_id=oats.id, amount_g=80)])
    )
    day = await service.get_day(today)
    logged = next(item for item in day.meals[0].entries if item.id == entry.id)
    assert logged.ingredients is not None
    assert len(logged.ingredients) == 2

    before = day.totals["kcal"]
    parts = await service.explode_entry(entry.id)
    assert [(part.food_id, part.amount_g, part.meal) for part in parts] == [
        (oats.id, 90, "breakfast"),
        (milk.id, 300, "breakfast"),
    ]
    after = await service.get_day(today)
    assert after.totals["kcal"] == pytest.approx(before)
    assert entry.id not in [item.id for item in after.meals[0].entries]

    with pytest.raises(ValidationFailedError):
        await service.explode_entry(parts[0].id)  # a single food cannot be exploded


async def test_changing_the_amount_scales_the_ingredients_and_copy_keeps_them(
    scope: Scope, today: date
) -> None:
    service = scope.service(NutritionService)
    oats, milk = await _foods(scope)
    meal = await service.create_meal(
        SavedMealIn(
            name="Brei",
            items=[MealItemIn(food_id=oats.id, amount_g=50), MealItemIn(food_id=milk.id, amount_g=150)],
        )
    )
    entry = await service.log_meal(meal.id, LogMealIn())
    changed = await service.update_entry(entry.id, EntryUpdate(amount_g=100))  # half of 200 g
    assert changed.ingredients is not None
    assert [item.amount_g for item in changed.ingredients] == [25, 75]
    assert changed.servings == 0.5

    copies = await service.copy_day(CopyDayIn(source_day=today, target_day=date(today.year + 1, 1, 1)))
    copied = next(item for item in copies if item.saved_meal_id == meal.id)
    assert copied.ingredients is not None
    assert [item.amount_g for item in copied.ingredients] == [25, 75]


async def test_save_a_days_meal_and_recent_foods_skip_meals(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    oats, milk = await _foods(scope)
    await service.add_entry(EntryIn(food_id=oats.id, amount_g=40, meal="lunch"))
    inner = await service.create_meal(
        SavedMealIn(name="Milch", items=[MealItemIn(food_id=milk.id, amount_g=250)])
    )
    await service.log_meal(inner.id, LogMealIn(meal="lunch"))

    saved = await service.meal_from_day(MealFromDayIn(day=today, meal="lunch", name="Mittag"))
    assert [(item.food_name, item.amount_g) for item in saved.items] == [(oats.name, 40), (milk.name, 250)]

    recent = [usage.food.id for usage in await service.recent_foods()]
    assert oats.id in recent
    assert milk.id not in recent  # only part of a logged meal

    with pytest.raises(ValidationFailedError):
        await service.meal_from_day(MealFromDayIn(day=today, meal="dinner", name="Leer"))
    with pytest.raises(NotFoundError):
        await service.get_meal("01a0c450-6c00-7000-8000-000000000999")


async def _call(runtime: Runtime, name: str, /, **arguments: object) -> ToolResult:
    async with runtime.scope() as scope:
        return await runtime.tools.call(scope, ToolCall(name=name, arguments=arguments))


async def test_meal_tools_with_undo(frozen_runtime: Runtime) -> None:
    async with frozen_runtime.scope() as scope:
        oats, milk = await _foods(scope)
    created = await _call(
        frozen_runtime,
        "nutrition_create_meal",
        name="Overnight Test",
        items=[{"food_id": oats.id, "amount_g": 60}, {"food_id": milk.id, "amount_g": 200}],
    )
    assert created.summary.startswith('Meal "Overnight Test" saved – ')
    assert created.summary.endswith(" kcal per portion")
    listed = await _call(frozen_runtime, "nutrition_list_meals")
    assert "Overnight Test" in listed.summary

    logged = await _call(
        frozen_runtime, "nutrition_log_meal", name="overnight test", portions=2, meal="breakfast"
    )
    assert logged.summary.startswith("Logged: 2 × portion (520 g) Overnight Test")
    assert logged.undo is not None
    deleted = await _call(frozen_runtime, logged.undo.name, **logged.undo.arguments)
    assert deleted.undo is not None
    assert deleted.undo.name == "nutrition_log_meal"
    again = await _call(frozen_runtime, deleted.undo.name, **deleted.undo.arguments)
    assert again.data["amountG"] == 520

    assert created.undo is not None
    removed = await _call(frozen_runtime, created.undo.name, **created.undo.arguments)
    assert removed.summary == 'Meal "Overnight Test" deleted'


@pytest.mark.usefixtures("german")
async def test_meal_tools_in_german(frozen_runtime: Runtime) -> None:
    async with frozen_runtime.scope() as scope:
        oats, milk = await _foods(scope)
    created = await _call(
        frozen_runtime,
        "nutrition_create_meal",
        name="Overnight Deutsch",
        items=[{"food_id": oats.id, "amount_g": 60}, {"food_id": milk.id, "amount_g": 200}],
    )
    assert created.summary == "Mahlzeit „Overnight Deutsch“ gespeichert – 302 kcal pro Portion"
    logged = await _call(frozen_runtime, "nutrition_log_meal", name="overnight deutsch", portions=1.5)
    assert logged.summary == "Eingetragen: 1,5 × Portion (390 g) Overnight Deutsch – 453 kcal"
    with pytest.raises(NotFoundError) as missing:
        await _call(frozen_runtime, "nutrition_log_meal", name="gibt es nicht")
    assert missing.value.detail_in("de") == "Keine gespeicherte Mahlzeit „gibt es nicht“."
    assert logged.undo is not None
    assert created.undo is not None
    await _call(frozen_runtime, logged.undo.name, **logged.undo.arguments)
    removed = await _call(frozen_runtime, created.undo.name, **created.undo.arguments)
    assert removed.summary == "Mahlzeit „Overnight Deutsch“ gelöscht"
