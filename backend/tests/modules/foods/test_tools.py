# SPDX-License-Identifier: AGPL-3.0-only

import random

import pytest

from halewise.contracts.tools import ToolCall
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.runtime import Runtime
from halewise.modules.foods.ports import FoodService


async def test_search_tool_reports_ids_and_macros(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        result = await runtime.tools.call(scope, ToolCall(name="foods_search", arguments={"query": "skyr"}))
    assert result.summary.endswith('for "skyr"')
    first = result.data["foods"][0]
    assert first["name"] == "Skyr, plain"
    assert first["per100g"] == {"kcal": 65, "protein": 11, "fat": 0.2, "carbs": 4}
    assert first["servings"] == [
        {"label": "1 pot", "grams": 150},
        {"label": "1 large pot", "grams": 450},
    ]
    assert result.undo is None


@pytest.mark.usefixtures("german")
async def test_search_tool_answers_in_german(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        result = await runtime.tools.call(scope, ToolCall(name="foods_search", arguments={"query": "skyr"}))
        missing = await runtime.tools.call(
            scope, ToolCall(name="foods_search", arguments={"query": "xyzzyq"})
        )
    assert result.summary.endswith("Treffer für „skyr“")
    first = result.data["foods"][0]
    assert first["name"] == "Skyr natur"
    assert first["servings"][1] == {"label": "1 großer Becher", "grams": 450}
    assert missing.summary == "Nichts gefunden für „xyzzyq“"


async def test_search_tool_without_hits(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        result = await runtime.tools.call(scope, ToolCall(name="foods_search", arguments={"query": "xyzzyq"}))
    assert result.summary == 'Nothing found for "xyzzyq"'


async def test_create_tool_offers_undo(runtime: Runtime) -> None:
    arguments = {
        "name": "Omas Linsensuppe",
        "kcal": 95.5,
        "protein": 6,
        "serving_label": "1 Teller",
        "serving_grams": 350,
    }
    async with runtime.scope() as scope:
        result = await runtime.tools.call(scope, ToolCall(name="foods_create", arguments=arguments))
    assert result.summary == "Food created: Omas Linsensuppe (95.5 kcal/100 g)"
    assert result.undo is not None
    assert result.undo.name == "foods_delete"
    food_id = result.data["foodId"]

    async with runtime.scope() as scope:
        food = await scope.service(FoodService).get(food_id)
    assert food.nutrients == {"kcal": 95.5, "protein": 6}
    assert [(s.label, s.grams) for s in food.servings] == [("1 Teller", 350)]

    async with runtime.scope() as scope:
        undone = await runtime.tools.call(scope, result.undo)
    assert undone.summary == "Food deleted"
    async with runtime.scope() as scope:
        with pytest.raises(NotFoundError):
            await scope.service(FoodService).get(food_id)


async def test_create_tool_takes_micros_and_the_web_source(runtime: Runtime) -> None:
    arguments = {
        "name": "Web-Tofu Räucher",
        "brand": "Testmarke",
        "kcal": 155,
        "protein": 17,
        "fat": 9,
        "micros": {"calcium": 350, "iron": 2.7},
        "source_url": "https://example.org/produkte/tofu",
    }
    async with runtime.scope() as scope:
        result = await runtime.tools.call(scope, ToolCall(name="foods_create", arguments=arguments))
    assert result.summary == (
        "Food created: Web-Tofu Räucher (155 kcal/100 g, source: https://example.org/produkte/tofu)"
    )
    assert result.data["sourceUrl"] == "https://example.org/produkte/tofu"
    async with runtime.scope() as scope:
        food = await scope.service(FoodService).get(result.data["foodId"])
    assert (food.nutrients["calcium"], food.nutrients["iron"]) == (350, 2.7)
    assert food.source_url == "https://example.org/produkte/tofu"


@pytest.mark.usefixtures("german")
async def test_create_tool_answers_in_german(runtime: Runtime) -> None:
    arguments = {
        "name": "Omas Linsensuppe",
        "kcal": 95.5,
        "serving_grams": 350,
        "source_url": "https://e.org/x",
    }
    async with runtime.scope() as scope:
        result = await runtime.tools.call(scope, ToolCall(name="foods_create", arguments=arguments))
        assert result.undo is not None
        food = await scope.service(FoodService).get(result.data["foodId"])
        undone = await runtime.tools.call(scope, result.undo)
    assert (
        result.summary == "Lebensmittel angelegt: Omas Linsensuppe (95,5 kcal/100 g, Quelle: https://e.org/x)"
    )
    assert [(s.label, s.grams) for s in food.servings] == [("1 Portion", 350)]
    assert undone.summary == "Lebensmittel gelöscht"


async def test_create_tool_names_a_default_serving(runtime: Runtime) -> None:
    arguments = {"name": "Linsensuppe", "kcal": 95, "serving_grams": 350}
    async with runtime.scope() as scope:
        result = await runtime.tools.call(scope, ToolCall(name="foods_create", arguments=arguments))
        food = await scope.service(FoodService).get(result.data["foodId"])
    assert [(s.label, s.grams) for s in food.servings] == [("1 portion", 350)]


async def test_create_tool_rejects_unknown_micros(runtime: Runtime) -> None:
    arguments = {"name": "Unsinn", "kcal": 100, "micros": {"vitamin_x": 1}}
    async with runtime.scope() as scope:
        with pytest.raises(ValidationFailedError):
            await runtime.tools.call(scope, ToolCall(name="foods_create", arguments=arguments))


async def test_create_tool_stores_the_barcode_so_the_next_scan_finds_it(runtime: Runtime) -> None:
    barcode = f"29{random.randrange(10**10, 10**11)}"  # unique per run, the test database is shared
    arguments = {"name": "Scan-Riegel", "kcal": 410, "protein": 20, "barcode": barcode}
    async with runtime.scope() as scope:
        result = await runtime.tools.call(scope, ToolCall(name="foods_create", arguments=arguments))
    async with runtime.scope() as scope:
        found = await scope.service(FoodService).by_barcode(barcode)
    assert (found.id, found.barcode, found.source) == (result.data["foodId"], barcode, "custom")

    async with runtime.scope() as scope:
        with pytest.raises(ValidationFailedError):
            await runtime.tools.call(
                scope, ToolCall(name="foods_create", arguments={**arguments, "barcode": "12ab"})
            )
