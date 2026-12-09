# SPDX-License-Identifier: AGPL-3.0-only

"""Estimated ingredients and composite entries (e.g. a meal estimated from a photo)."""

import uuid
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.runtime import Runtime, Scope
from halewise.modules.foods.ports import Food, FoodIn, FoodService
from halewise.modules.nutrition.ports import (
    CompositeEntryIn,
    CopyDayIn,
    EntryUpdate,
    IngredientIn,
    MealFromDayIn,
    NutritionService,
)

CSRF = {"X-Halewise": "1"}


async def _sponge(scope: Scope) -> Food:
    """A custom food with a unique name (other tests search the shared database by name)."""
    tag = uuid.uuid4().hex[:6]
    return await scope.service(FoodService).create(
        FoodIn(name=f"Biskuit {tag}", nutrients={"kcal": 300, "protein": 8, "fat": 5, "carbs": 55})
    )


def _cake(sponge: Food) -> CompositeEntryIn:
    """A slice of cake: sponge from the database, cream estimated."""
    return CompositeEntryIn(
        name="Stück Torte",
        meal="snack",
        ingredients=[
            IngredientIn(food_id=sponge.id, amount_g=60),
            IngredientIn(
                name="Buttercreme",
                amount_g=40,
                nutrients={"kcal": 220, "fat": 20, "carbs": 10, "protein": 1, "made_up": 3},
            ),
        ],
    )


async def test_composite_entry_with_stored_and_estimated_ingredients(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    sponge = await _sponge(scope)
    entry = await service.add_composite_entry(_cake(sponge))

    assert (entry.food_id, entry.saved_meal_id, entry.food_name) == (None, None, "Stück Torte")
    assert (entry.day, entry.meal, entry.amount_g, entry.servings) == (today, "snack", 100, None)
    assert entry.estimated
    assert entry.nutrients["kcal"] == pytest.approx(180 + 220)
    assert entry.ingredients is not None
    first, second = entry.ingredients
    assert (first.food_id, first.food_name, first.amount_g, first.estimated) == (
        sponge.id,
        sponge.name,
        60,
        False,
    )
    assert first.nutrients["kcal"] == pytest.approx(180)
    assert (second.food_id, second.food_name, second.amount_g, second.estimated) == (
        None,
        "Buttercreme",
        40,
        True,
    )
    assert "made_up" not in second.nutrients  # unknown codes are dropped

    day = await service.get_day(today)
    assert day.totals["kcal"] == pytest.approx(400)
    assert day.meals[3].entries[0].estimated

    # recent foods only list foods logged on their own
    assert sponge.id not in [usage.food.id for usage in await service.recent_foods()]


async def test_single_estimate_becomes_a_plain_entry_that_scales(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    entry = await service.add_composite_entry(
        CompositeEntryIn(
            ingredients=[IngredientIn(name="Croissant", amount_g=60, nutrients={"kcal": 240, "fat": 12})]
        )
    )
    assert (entry.food_id, entry.food_name, entry.ingredients, entry.estimated) == (
        None,
        "Croissant",
        None,
        True,
    )
    assert entry.meal == "breakfast"  # 08:00 local time

    changed = await service.update_entry(entry.id, EntryUpdate(amount_g=90))
    assert changed.nutrients == {"kcal": 360, "fat": 18}
    assert changed.estimated

    with pytest.raises(ValidationFailedError):
        await service.explode_entry(entry.id)  # a single estimate is no dish
    with pytest.raises(ValidationFailedError):
        await service.update_entry(entry.id, EntryUpdate(ingredient_amounts=[50]))

    copies = await service.copy_day(CopyDayIn(source_day=today, target_day=today + timedelta(days=400)))
    assert [(copy.food_name, copy.estimated) for copy in copies] == [("Croissant", True)]


async def test_stored_food_with_estimated_grams(scope: Scope) -> None:
    service = scope.service(NutritionService)
    sponge = await _sponge(scope)
    entry = await service.add_composite_entry(
        CompositeEntryIn(ingredients=[IngredientIn(food_id=sponge.id, amount_g=50, estimated=True)])
    )
    assert (entry.food_id, entry.food_name, entry.food_brand, entry.estimated) == (
        sponge.id,
        sponge.name,
        None,
        True,
    )
    assert entry.nutrients["kcal"] == pytest.approx(150)

    with pytest.raises(NotFoundError):
        await service.add_composite_entry(
            CompositeEntryIn(ingredients=[IngredientIn(food_id=str(uuid.uuid4()), amount_g=50)])
        )
    with pytest.raises(ValidationFailedError):
        await service.add_composite_entry(
            CompositeEntryIn(
                name="Zu viel",
                ingredients=[
                    IngredientIn(name="A", amount_g=3000, nutrients={"kcal": 1}),
                    IngredientIn(name="B", amount_g=3000, nutrients={"kcal": 1}),
                ],
            )
        )


def test_input_rules() -> None:
    with pytest.raises(ValidationError):
        IngredientIn(amount_g=40)  # neither a food nor an estimate
    with pytest.raises(ValidationError):
        IngredientIn(name="Buttercreme", amount_g=40)  # no nutrients
    with pytest.raises(ValidationError):
        IngredientIn(name="Buttercreme", amount_g=40, nutrients={"fat": 20})  # no kcal
    with pytest.raises(ValidationError):
        CompositeEntryIn(
            ingredients=[
                IngredientIn(name="A", amount_g=1, nutrients={"kcal": 1}),
                IngredientIn(name="B", amount_g=1, nutrients={"kcal": 1}),
            ]
        )  # several ingredients need a name
    with pytest.raises(ValidationError):
        EntryUpdate(amount_g=10, ingredient_amounts=[10])
    with pytest.raises(ValidationError):
        EntryUpdate(ingredient_amounts=[0])


async def test_edit_single_ingredients_explode_and_save_as_meal(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    sponge = await _sponge(scope)
    entry = await service.add_composite_entry(_cake(sponge))

    # all grams scale together
    half = await service.update_entry(entry.id, EntryUpdate(amount_g=50))
    assert half.ingredients is not None
    assert [(item.amount_g, item.estimated) for item in half.ingredients] == [(30, False), (20, True)]
    assert half.nutrients["kcal"] == pytest.approx(200)

    # one ingredient changes: only its nutrients scale, the entry is the new sum
    changed = await service.update_entry(entry.id, EntryUpdate(ingredient_amounts=[30, 60]))
    assert changed.ingredients is not None
    assert [item.amount_g for item in changed.ingredients] == [30, 60]
    assert changed.ingredients[1].nutrients["kcal"] == pytest.approx(330)
    assert changed.amount_g == 90
    assert changed.nutrients["kcal"] == pytest.approx(90 + 330)
    with pytest.raises(ValidationFailedError):
        await service.update_entry(entry.id, EntryUpdate(ingredient_amounts=[30]))  # wrong count

    # saving the meal keeps stored foods only
    saved = await service.meal_from_day(MealFromDayIn(day=today, meal="snack", name="Kuchenrest"))
    assert [(item.food_id, item.amount_g) for item in saved.items] == [(sponge.id, 30)]

    parts = await service.explode_entry(entry.id)
    assert [(part.food_id, part.food_name, part.amount_g, part.estimated) for part in parts] == [
        (sponge.id, sponge.name, 30, False),
        (None, "Buttercreme", 60, True),
    ]
    assert parts[1].nutrients["kcal"] == pytest.approx(330)
    after = await service.get_day(today)
    assert after.totals["kcal"] == pytest.approx(420)

    # an exploded estimate is a plain estimated entry that still scales
    rescaled = await service.update_entry(parts[1].id, EntryUpdate(amount_g=30))
    assert rescaled.nutrients["kcal"] == pytest.approx(165)


async def _call(runtime: Runtime, name: str, /, **arguments: object) -> ToolResult:
    async with runtime.scope() as scope:
        return await runtime.tools.call(scope, ToolCall(name=name, arguments=arguments))


async def test_composite_tool_with_undo_and_redo(frozen_runtime: Runtime, today: date) -> None:
    async with frozen_runtime.scope() as scope:
        sponge = await _sponge(scope)
    result = await _call(
        frozen_runtime,
        "nutrition_add_composite_entry",
        name="Stück Torte",
        meal="snack",
        ingredients=[
            {"food_id": sponge.id, "amount_g": 60},
            {"name": "Buttercreme", "amount_g": 40, "nutrients": {"kcal": 220, "fat": 20}},
        ],
    )
    assert result.summary == "Logged: 100 g Stück Torte (estimated) – 400 kcal"
    assert result.data["estimated"] is True
    assert [item["estimated"] for item in result.data["ingredients"]] == [False, True]
    assert result.undo is not None

    deleted = await _call(frozen_runtime, result.undo.name, **result.undo.arguments)
    assert deleted.undo is not None
    assert deleted.undo.name == "nutrition_add_composite_entry"
    redone = await _call(frozen_runtime, deleted.undo.name, **deleted.undo.arguments)
    assert redone.summary == result.summary
    assert redone.data["meal"] == "snack"

    single = await _call(
        frozen_runtime,
        "nutrition_add_composite_entry",
        ingredients=[{"name": "Brezel", "amount_g": 80, "nutrients": {"kcal": 220}}],
    )
    assert single.summary == "Logged: 80 g Brezel (estimated) – 220 kcal"
    removed = await _call(frozen_runtime, "nutrition_delete_entry", entry_id=single.data["entryId"])
    assert removed.undo is not None
    restored = await _call(frozen_runtime, removed.undo.name, **removed.undo.arguments)
    assert restored.summary == single.summary

    with pytest.raises(ValidationFailedError):
        await _call(frozen_runtime, "nutrition_add_composite_entry", ingredients=[{"amount_g": 80}])

    for item in (redone, restored):
        await _call(frozen_runtime, "nutrition_delete_entry", entry_id=item.data["entryId"])
    async with frozen_runtime.scope() as scope:
        assert (await scope.service(NutritionService).get_day(today)).totals == {}


async def test_composite_endpoint(client: AsyncClient, today: date) -> None:
    created = await client.post(
        "/api/nutrition/entries/composite",
        json={
            "name": "Teller vom Buffet",
            "day": today.isoformat(),
            "meal": "lunch",
            "ingredients": [
                {"name": "Kartoffelsalat", "amountG": 150, "nutrients": {"kcal": 200}},
                {"name": "Frikadelle", "amountG": 100, "nutrients": {"kcal": 250, "protein": 15}},
            ],
        },
    )
    assert created.status_code == 201
    entry = created.json()
    assert (entry["estimated"], entry["amountG"], entry["nutrients"]["kcal"]) == (True, 250, 450)
    assert [item["estimated"] for item in entry["ingredients"]] == [True, True]

    patched = await client.patch(
        f"/api/nutrition/entries/{entry['id']}", json={"ingredientAmounts": [75, 100]}
    )
    assert patched.status_code == 200
    assert patched.json()["nutrients"]["kcal"] == 350

    invalid = await client.post(
        "/api/nutrition/entries/composite", json={"ingredients": [{"name": "X", "amountG": 10}]}
    )
    assert invalid.status_code == 422
    assert (await client.delete(f"/api/nutrition/entries/{entry['id']}", headers=CSRF)).status_code == 204
