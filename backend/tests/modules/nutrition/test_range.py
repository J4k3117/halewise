# SPDX-License-Identifier: AGPL-3.0-only

"""Range queries (``get_range``) and the budget history (``valid_from``)."""

from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import event, select

from halewise.core.clock import FrozenClock
from halewise.core.errors import ValidationFailedError
from halewise.core.runtime import Scope
from halewise.modules.foods.ports import FoodIn, FoodService
from halewise.modules.nutrition.models import BudgetRow
from halewise.modules.nutrition.ports import (
    DEFAULT_BUDGET,
    MAX_RANGE_DAYS,
    Budget,
    BudgetUpdate,
    EntryIn,
    NutritionService,
)
from halewise.modules.nutrition.service import budget_on


def _period(valid_from: date, kcal: float) -> BudgetRow:
    return BudgetRow(valid_from=valid_from, kcal=kcal, protein=100, fat=60, carbs=200)


def test_budget_on_picks_the_period_of_the_day() -> None:
    first, second = date(2026, 1, 10), date(2026, 2, 1)
    rows = [_period(first, 2000), _period(second, 1800)]
    assert budget_on([], first) == DEFAULT_BUDGET
    assert budget_on(rows, date(2026, 1, 1)).kcal == 2000  # before the history: earliest period
    assert budget_on(rows, first).kcal == 2000
    assert budget_on(rows, second - timedelta(days=1)).kcal == 2000
    assert budget_on(rows, second).kcal == 1800
    assert budget_on(rows, date(2030, 1, 1)).kcal == 1800


async def test_range_sums_every_day_with_its_budget(scope: Scope, clock: FrozenClock, today: date) -> None:
    service = scope.service(NutritionService)
    foods = scope.service(FoodService)
    oats = await foods.create(FoodIn(name="Hafer", nutrients={"kcal": 370, "protein": 13, "iron": 4.2}))
    milk = await foods.create(FoodIn(name="Milch", nutrients={"kcal": 64, "protein": 3.4, "calcium": 120}))
    start = today
    await service.set_budget(BudgetUpdate(kcal=2000, protein=150, fat=70, carbs=250))
    await service.add_entry(EntryIn(food_id=oats.id, amount_g=100, day=start))
    await service.add_entry(EntryIn(food_id=milk.id, amount_g=200, day=start))
    await service.add_entry(
        EntryIn(food_id=milk.id, amount_g=100, day=start + timedelta(days=3), meal="snack")
    )
    clock.advance(timedelta(days=4))
    await service.set_budget(BudgetUpdate(kcal=1800))  # from the fifth day on

    days = await service.get_range(start, start + timedelta(days=4))

    assert [item.day for item in days] == [start + timedelta(days=offset) for offset in range(5)]
    first = days[0]
    assert first.entry_count == 2
    assert first.totals == {"kcal": 498, "protein": 19.8, "iron": 4.2, "calcium": 240}
    assert first.budget.kcal == 2000
    assert first.remaining.kcal == 1502
    assert days[1].entry_count == 0
    assert days[1].totals == {}
    assert days[1].remaining.kcal == 2000
    assert days[3].totals == {"kcal": 64, "protein": 3.4, "calcium": 120}
    assert days[3].budget.kcal == 2000  # old days keep their budget
    assert days[4].budget == Budget(kcal=1800, protein=150, fat=70, carbs=250)
    for item in days:  # the range agrees with the single day view
        summary = await service.get_day(item.day)
        assert (summary.totals, summary.budget, summary.remaining) == (
            item.totals,
            item.budget,
            item.remaining,
        )


async def test_range_uses_a_fixed_number_of_queries(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    statements: list[str] = []

    def count(*_: object) -> None:
        statements.append("x")

    engine = scope.session.get_bind()
    event.listen(engine, "before_cursor_execute", count)
    try:
        await service.get_range(today - timedelta(days=6), today)
        week = len(statements)
        statements.clear()
        await service.get_range(today - timedelta(days=365), today)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(statements) == week <= 3


async def test_range_limits(scope: Scope, today: date) -> None:
    service = scope.service(NutritionService)
    assert len(await service.get_range(today, today)) == 1
    with pytest.raises(ValidationFailedError):
        await service.get_range(today, today - timedelta(days=1))
    with pytest.raises(ValidationFailedError):
        await service.get_range(today - timedelta(days=MAX_RANGE_DAYS), today)
    assert len(await service.get_range(today - timedelta(days=MAX_RANGE_DAYS - 1), today)) == MAX_RANGE_DAYS


async def test_budget_changes_start_a_new_period(scope: Scope, clock: FrozenClock, today: date) -> None:
    service = scope.service(NutritionService)
    await service.set_budget(BudgetUpdate(kcal=2500, protein=180, fat=80, carbs=280))
    await service.set_budget(BudgetUpdate(kcal=2400))  # same day: same period
    clock.advance(timedelta(days=2))
    budget = await service.set_budget(BudgetUpdate(protein=170))
    assert (budget.kcal, budget.protein) == (2400, 170)
    assert await service.get_budget() == budget
    assert (await service.get_day(today)).budget.protein == 180
    assert (await service.get_day(today + timedelta(days=1))).budget.protein == 180
    assert (await service.get_day(today + timedelta(days=2))).budget.protein == 170

    # changing back to the previous budget (e.g. an undo) removes today's period again
    await service.set_budget(BudgetUpdate(protein=180))
    periods = (await scope.session.scalars(select(BudgetRow.valid_from))).all()
    assert today in periods
    assert today + timedelta(days=2) not in periods
    assert (await service.get_budget()).protein == 180


async def test_range_api(client: AsyncClient) -> None:
    day = date(2031, 5, 4)
    response = await client.get(
        "/api/nutrition/days", params={"from": day.isoformat(), "to": (day + timedelta(days=6)).isoformat()}
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 7
    assert set(body[0]) == {"day", "entryCount", "totals", "budget", "remaining"}
    assert body[0]["entryCount"] == 0
    reversed_range = await client.get(
        "/api/nutrition/days", params={"from": day.isoformat(), "to": (day - timedelta(days=1)).isoformat()}
    )
    assert reversed_range.status_code == 422
    assert (await client.get("/api/nutrition/days", params={"from": day.isoformat()})).status_code == 422
