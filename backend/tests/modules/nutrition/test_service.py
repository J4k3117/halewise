# SPDX-License-Identifier: AGPL-3.0-only

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from halewise.contracts.events import DiaryChanged
from halewise.core.clock import FrozenClock
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.runtime import Runtime, Scope
from halewise.modules.foods.ports import Food, FoodIn, FoodService, Serving
from halewise.modules.nutrition.ports import (
    BudgetUpdate,
    CopyDayIn,
    EntryIn,
    EntryUpdate,
    NutritionService,
)
from halewise.modules.nutrition.service import meal_for_hour


async def _food(scope: Scope, query: str) -> Food:
    return (await scope.service(FoodService).search(query))[0]


async def test_entry_snapshots_nutrients_for_the_amount(scope: Scope, today: date) -> None:
    skyr = await _food(scope, "skyr")
    entry = await scope.service(NutritionService).add_entry(EntryIn(food_id=skyr.id, amount_g=200))
    assert entry.day == today
    assert entry.meal == "breakfast"  # 07:30/08:30 local time
    assert entry.food_name == "Skyr, plain"
    assert entry.food_brand == "Hofmolkerei"
    assert entry.amount_g == 200
    assert entry.nutrients["kcal"] == 130
    assert entry.nutrients["protein"] == 22
    assert entry.nutrients["calcium"] == 200
    assert "iron" not in entry.nutrients  # unknown stays unknown


async def test_amount_in_servings(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    skyr = await _food(scope, "skyr")
    cup = await service.add_entry(EntryIn(food_id=skyr.id, servings=1, meal="snack"))
    assert (cup.amount_g, cup.serving_label, cup.servings) == (150, "1 pot", 1)
    big = await service.add_entry(EntryIn(food_id=skyr.id, servings=2, serving_label="1 LARGE pot".lower()))
    assert big.amount_g == 900
    with pytest.raises(ValidationFailedError) as unknown:
        await service.add_entry(EntryIn(food_id=skyr.id, servings=1, serving_label="1 bucket"))
    assert unknown.value.detail == '"Skyr, plain" has no serving "1 bucket" (available: 1 pot, 1 large pot).'
    plain = await scope.service(FoodService).create(FoodIn(name="Ohne Portion", nutrients={"kcal": 100}))
    with pytest.raises(ValidationFailedError) as no_serving:
        await service.add_entry(EntryIn(food_id=plain.id, servings=1))
    assert no_serving.value.detail == '"Ohne Portion" has no serving size - give the amount in grams.'
    assert (
        no_serving.value.detail_in("de")
        == "„Ohne Portion“ hat keine Portionsgröße – gib die Menge in Gramm an."
    )


async def test_amount_in_german_servings(scope: Scope) -> None:
    scope.use_language("de")
    service = scope.service(NutritionService)
    skyr = await _food(scope, "skyr")
    big = await service.add_entry(
        EntryIn(food_id=skyr.id, servings=2, serving_label="1 GROSSER Becher".lower(), meal="snack")
    )
    assert (big.food_name, big.amount_g, big.serving_label) == ("Skyr natur", 900, "1 großer Becher")
    with pytest.raises(ValidationFailedError) as unknown:
        await service.add_entry(EntryIn(food_id=skyr.id, servings=1, serving_label="1 Eimer"))
    assert unknown.value.detail_in("de") == (
        "„Skyr natur“ hat keine Portion „1 Eimer“ (vorhanden: 1 Becher, 1 großer Becher)."
    )


def test_entry_needs_exactly_one_amount() -> None:
    with pytest.raises(ValidationError):
        EntryIn(food_id="x")
    with pytest.raises(ValidationError):
        EntryIn(food_id="x", amount_g=100, servings=1)


async def test_unknown_food(scope: Scope) -> None:
    with pytest.raises(NotFoundError):
        await scope.service(NutritionService).add_entry(
            EntryIn(food_id="00000000-0000-7000-8000-000000000000", amount_g=1)
        )


async def test_day_summary_totals_per_meal_and_remaining_budget(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    await service.set_budget(BudgetUpdate(kcal=2000, protein=160, fat=70, carbs=200))
    oats = await _food(scope, "rolled oats")
    milk = await _food(scope, "milk")
    chicken = await _food(scope, "chicken breast")
    await service.add_entry(EntryIn(food_id=oats.id, amount_g=50, meal="breakfast"))
    await service.add_entry(EntryIn(food_id=milk.id, amount_g=200, meal="breakfast"))
    await service.add_entry(EntryIn(food_id=chicken.id, amount_g=150, meal="dinner"))
    await service.add_entry(
        EntryIn(food_id=chicken.id, amount_g=100, meal="lunch", day=today + timedelta(days=1))
    )

    summary = await service.get_day(today)
    assert [meal.meal for meal in summary.meals] == ["breakfast", "lunch", "dinner", "snack"]
    breakfast, lunch, dinner, snack = summary.meals
    assert [entry.food_name for entry in breakfast.entries] == ["Rolled oats (wholegrain)", "Milk 1.5 %"]
    assert breakfast.totals["kcal"] == pytest.approx(186 + 94)
    assert breakfast.totals["protein"] == pytest.approx(6.75 + 6.8)
    assert lunch.entries == []
    assert lunch.totals == {}
    assert dinner.totals["kcal"] == pytest.approx(165)
    assert snack.entries == []
    assert summary.totals["kcal"] == pytest.approx(186 + 94 + 165)
    assert summary.totals["calcium"] == pytest.approx(240)  # oats do not know calcium; milk does
    assert summary.budget.kcal == 2000
    assert summary.remaining.kcal == pytest.approx(2000 - 445)
    assert summary.remaining.protein == pytest.approx(round(160 - (6.75 + 6.8 + 35.25), 1))


async def test_over_budget_goes_negative(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    await service.set_budget(BudgetUpdate(kcal=100))
    oil = await _food(scope, "olive oil")
    await service.add_entry(EntryIn(food_id=oil.id, amount_g=50))
    assert (await service.get_day(today)).remaining.kcal == pytest.approx(100 - 442)


async def test_update_scales_the_snapshot_and_moves_the_entry(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    skyr = await _food(scope, "skyr")
    entry = await service.add_entry(EntryIn(food_id=skyr.id, servings=1))
    updated = await service.update_entry(entry.id, EntryUpdate(amount_g=300))
    assert updated.amount_g == 300
    assert updated.servings == 2
    assert updated.nutrients["kcal"] == pytest.approx(195)
    tomorrow = today + timedelta(days=1)
    moved = await service.update_entry(entry.id, EntryUpdate(meal="dinner", day=tomorrow))
    assert (moved.meal, moved.day) == ("dinner", tomorrow)
    assert [e.id for e in (await service.get_day(tomorrow)).meals[2].entries] == [entry.id]
    with pytest.raises(NotFoundError):
        await service.update_entry("nope", EntryUpdate(meal="lunch"))


async def test_delete_entry(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    apple = await _food(scope, "apple")
    entry = await service.add_entry(EntryIn(food_id=apple.id, amount_g=180))
    deleted = await service.delete_entry(entry.id)
    assert deleted.id == entry.id
    assert (await service.get_day(today)).totals == {}
    with pytest.raises(NotFoundError):
        await service.delete_entry(entry.id)


async def test_copy_day(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    yesterday = today - timedelta(days=1)
    egg = await _food(scope, "egg")
    bread = await _food(scope, "wholegrain bread")
    await service.add_entry(EntryIn(food_id=egg.id, servings=2, meal="breakfast", day=yesterday))
    await service.add_entry(EntryIn(food_id=bread.id, amount_g=100, meal="lunch", day=yesterday))

    copied = await service.copy_day(CopyDayIn(source_day=yesterday, target_day=today))
    assert [(e.food_name, e.meal, e.day, e.servings) for e in copied] == [
        ("Egg (chicken)", "breakfast", today, 2),
        ("Wholegrain bread", "lunch", today, None),
    ]
    summary = await service.get_day(today)
    assert summary.totals == (await service.get_day(yesterday)).totals

    only_lunch = await service.copy_day(
        CopyDayIn(source_day=yesterday, target_day=today + timedelta(days=1), meal="lunch")
    )
    assert [e.food_name for e in only_lunch] == ["Wholegrain bread"]
    assert await service.copy_day(CopyDayIn(source_day=today - timedelta(days=9), target_day=today)) == []
    with pytest.raises(ValidationFailedError) as same:
        await service.copy_day(CopyDayIn(source_day=today, target_day=today))
    assert (same.value.detail, same.value.detail_in("de")) == (
        "Source and target day are the same.",
        "Quell- und Zieltag sind gleich.",
    )


async def test_budget_update_keeps_omitted_values(scope: Scope) -> None:
    service = scope.service(NutritionService)
    await service.set_budget(BudgetUpdate(kcal=2500, protein=180, fat=80, carbs=280))
    budget = await service.set_budget(BudgetUpdate(protein=170))
    assert (budget.kcal, budget.protein, budget.fat, budget.carbs) == (2500, 170, 80, 280)
    assert await service.get_budget() == budget


async def test_recent_and_frequent_foods(scope: Scope, clock: FrozenClock, today: date) -> None:
    service = scope.service(NutritionService)
    banana = await _food(scope, "banana")
    quark = await _food(scope, "low-fat quark")
    for _ in range(3):
        clock.advance(minutes=1)
        await service.add_entry(EntryIn(food_id=banana.id, amount_g=120))
    clock.advance(minutes=1)
    await service.add_entry(EntryIn(food_id=quark.id, servings=1))

    recent = [usage.food.id for usage in await service.recent_foods(50)]
    assert recent.index(quark.id) < recent.index(banana.id)
    frequent = await service.frequent_foods(50, days=1)
    assert [usage.food.id for usage in frequent][:2] == [banana.id, quark.id]
    assert frequent[0].count == 3
    assert frequent[0].last_amount_g == 120
    assert frequent[0].last_day == today
    assert (frequent[1].last_serving_label, frequent[1].last_servings) == ("1 pack", 1)


async def test_entries_survive_a_deleted_food(scope: Scope, clock: FrozenClock, today: date) -> None:
    foods = scope.service(FoodService)
    service = scope.service(NutritionService)
    soup = await foods.create(
        FoodIn(name="Linsensuppe", nutrients={"kcal": 95}, servings=[Serving(label="1 Teller", grams=350)])
    )
    clock.advance(minutes=5)
    await service.add_entry(EntryIn(food_id=soup.id, servings=1))
    await foods.delete(soup.id)
    entries = [entry for meal in (await service.get_day(today)).meals for entry in meal.entries]
    assert [(e.food_name, e.nutrients["kcal"]) for e in entries] == [("Linsensuppe", 332.5)]
    assert soup.id not in [usage.food.id for usage in await service.recent_foods(50)]


async def test_changes_publish_diary_changed(frozen_runtime: Runtime, today: date) -> None:
    received: list[DiaryChanged] = []
    async with frozen_runtime.events.listen() as queue:
        async with frozen_runtime.scope() as scope:
            skyr = await _food(scope, "skyr")
            entry = await scope.service(NutritionService).add_entry(EntryIn(food_id=skyr.id, amount_g=100))
        async with frozen_runtime.scope() as scope:
            await scope.service(NutritionService).update_entry(
                entry.id, EntryUpdate(day=today + timedelta(days=2))
            )
        async with frozen_runtime.scope() as scope:
            await scope.service(NutritionService).delete_entry(entry.id)
        while not queue.empty():
            event = queue.get_nowait()
            if isinstance(event, DiaryChanged):
                received.append(event)
    assert [event.day for event in received] == [
        today,
        today,
        today + timedelta(days=2),
        today + timedelta(days=2),
    ]


@pytest.mark.parametrize(
    ("hour", "meal"),
    [
        (3, "snack"),
        (4, "breakfast"),
        (10, "breakfast"),
        (11, "lunch"),
        (14, "lunch"),
        (15, "snack"),
        (17, "dinner"),
        (21, "dinner"),
        (22, "snack"),
    ],
)
def test_meal_for_hour(hour: int, meal: str) -> None:
    assert meal_for_hour(hour) == meal
