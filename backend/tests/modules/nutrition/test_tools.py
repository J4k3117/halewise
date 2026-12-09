# SPDX-License-Identifier: AGPL-3.0-only

from datetime import date

import pytest

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.runtime import Runtime
from halewise.modules.nutrition.ports import NutritionService
from halewise.modules.nutrition.tools import fmt


async def _call(runtime: Runtime, name: str, /, **arguments: object) -> ToolResult:
    async with runtime.scope() as scope:
        return await runtime.tools.call(scope, ToolCall(name=name, arguments=arguments))


async def test_add_entry_from_a_sentence_like_request(frozen_runtime: Runtime, today: date) -> None:
    # "ich habe gerade 200 g Skyr gegessen"
    result = await _call(frozen_runtime, "nutrition_add_entry", food="Skyr", amount_g=200)
    assert result.summary == "Logged: 200 g Skyr, plain – 130 kcal, 22 g P"
    assert result.data["meal"] == "breakfast"
    assert result.data["day"] == today.isoformat()
    assert result.data["kcal"] == 130
    assert result.link == "/nutrition"
    assert result.undo is not None
    assert result.undo.name == "nutrition_delete_entry"

    undone = await _call(frozen_runtime, result.undo.name, **result.undo.arguments)
    assert undone.summary == "Deleted: 200 g Skyr, plain"
    async with frozen_runtime.scope() as scope:
        assert (await scope.service(NutritionService).get_day(today)).totals == {}

    # deleting can be undone as well
    assert undone.undo is not None
    redone = await _call(frozen_runtime, undone.undo.name, **undone.undo.arguments)
    assert redone.summary == result.summary
    await _call(frozen_runtime, "nutrition_delete_entry", entry_id=redone.data["entryId"])


async def test_add_entry_defaults_to_one_serving(frozen_runtime: Runtime, today: date) -> None:
    result = await _call(
        frozen_runtime, "nutrition_add_entry", food="skyr", meal="snack", day=today.isoformat()
    )
    assert result.summary == "Logged: 1 pot (150 g) Skyr, plain – 98 kcal, 17 g P"
    assert result.data["meal"] == "snack"
    two = await _call(frozen_runtime, "nutrition_add_entry", food_id=result.data["foodId"], servings=2)
    assert two.summary.startswith("Logged: 2 × 1 pot (300 g) Skyr, plain")
    for item in (result, two):
        await _call(frozen_runtime, "nutrition_delete_entry", entry_id=item.data["entryId"])


async def test_add_entry_without_servings_uses_100_g(frozen_runtime: Runtime) -> None:
    created = await _call(frozen_runtime, "foods_create", name="Toolsuppe", kcal=50, protein=2.5)
    result = await _call(frozen_runtime, "nutrition_add_entry", food_id=created.data["foodId"])
    assert result.summary == "Logged: 100 g Toolsuppe – 50 kcal, 3 g P"
    await _call(frozen_runtime, "nutrition_delete_entry", entry_id=result.data["entryId"])


@pytest.mark.usefixtures("german")
async def test_add_entry_answers_in_german(frozen_runtime: Runtime) -> None:
    result = await _call(frozen_runtime, "nutrition_add_entry", food="skyr", servings=2.5)
    assert result.summary == "Eingetragen: 2,5 × 1 Becher (375 g) Skyr natur – 244 kcal, 41 g P"
    undone = await _call(frozen_runtime, "nutrition_delete_entry", entry_id=result.data["entryId"])
    assert undone.summary == "Gelöscht: 2,5 × 1 Becher (375 g) Skyr natur"


async def test_add_entry_errors(frozen_runtime: Runtime) -> None:
    with pytest.raises(NotFoundError) as missing:
        await _call(frozen_runtime, "nutrition_add_entry", food="xyzzyqwert", amount_g=10)
    assert missing.value.detail == 'No food found for "xyzzyqwert".'
    assert missing.value.detail_in("de") == "Kein Lebensmittel gefunden für „xyzzyqwert“."
    with pytest.raises(ValidationFailedError):
        await _call(frozen_runtime, "nutrition_add_entry", amount_g=10)


async def test_get_day(frozen_runtime: Runtime, today: date) -> None:
    added = await _call(frozen_runtime, "nutrition_add_entry", food="banane", amount_g=120)
    result = await _call(frozen_runtime, "nutrition_get_day")
    assert result.summary.startswith("Today: 112 of ")
    assert result.data["day"] == today.isoformat()
    assert result.data["meals"][0]["entries"][0]["foodName"] == "Banana"
    other = await _call(frozen_runtime, "nutrition_get_day", day="2039-12-31")
    assert other.summary.startswith("2039-12-31: 0 of ")
    await _call(frozen_runtime, "nutrition_delete_entry", entry_id=added.data["entryId"])


@pytest.mark.usefixtures("german")
async def test_get_day_in_german(frozen_runtime: Runtime) -> None:
    today = await _call(frozen_runtime, "nutrition_get_day")
    other = await _call(frozen_runtime, "nutrition_get_day", day="2039-12-31")
    assert today.summary.startswith("Heute: ")
    assert other.summary.startswith("31.12.2039: 0 von ")
    assert other.summary.endswith(" g KH, 0 g Fett")


def test_numbers_follow_the_language() -> None:
    assert (fmt(1800, "en"), fmt(1800, "de")) == ("1,800", "1.800")
    assert (fmt(12.5, "en", 1), fmt(12.5, "de", 1)) == ("12.5", "12,5")
    assert (fmt(2.0, "en", 2), fmt(2.25, "de", 2), fmt(0.125, "en", 2)) == ("2", "2,25", "0.13")


async def test_set_budget_undo_restores_the_previous_budget(frozen_runtime: Runtime) -> None:
    async with frozen_runtime.scope() as scope:
        before = await scope.service(NutritionService).get_budget()
    result = await _call(frozen_runtime, "nutrition_set_budget", kcal=1800.0, protein=170.0)
    assert (
        result.summary
        == f"Budget: 1,800 kcal, 170 g protein, {fmt(before.carbs, 'en')} g carbs, {fmt(before.fat, 'en')} g fat"
    )
    assert result.undo is not None
    await _call(frozen_runtime, result.undo.name, **result.undo.arguments)
    async with frozen_runtime.scope() as scope:
        assert await scope.service(NutritionService).get_budget() == before
