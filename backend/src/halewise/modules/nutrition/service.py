# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.nutrition.ports.NutritionService`."""

import uuid
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from datetime import date, timedelta

from sqlalchemy import Float, cast, delete, func, select, true
from sqlalchemy.dialects.postgresql import distinct_on

from halewise.contracts.events import DiaryChanged
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.i18n import Text, tr
from halewise.core.runtime import Scope
from halewise.modules.foods.ports import (
    MACROS,
    Food,
    FoodService,
    Serving,
    add_nutrients,
    complete_nutrients,
    scale_nutrients,
)
from halewise.modules.nutrition.models import BudgetRow, DiaryEntryRow, SavedMealRow
from halewise.modules.nutrition.ports import (
    DEFAULT_BUDGET,
    MAX_AMOUNT_G,
    MAX_RANGE_DAYS,
    MEALS,
    Budget,
    BudgetUpdate,
    CompositeEntryIn,
    CopyDayIn,
    DaySummary,
    DayTotals,
    DiaryEntry,
    EntryIn,
    EntryUpdate,
    FoodUsage,
    Ingredient,
    IngredientIn,
    LogMealIn,
    Macros,
    Meal,
    MealFromDayIn,
    MealSummary,
    SavedMeal,
    SavedMealIn,
)


def to_dto(row: DiaryEntryRow) -> DiaryEntry:
    """Convert a row into the port DTO."""
    return DiaryEntry(
        id=row.id,
        day=row.day,
        meal=row.meal,  # pyright: ignore[reportArgumentType] - stored values are Meal literals
        food_id=row.food_id,
        food_name=row.food_name,
        food_brand=row.food_brand,
        amount_g=row.amount_g,
        serving_label=row.serving_label,
        servings=row.servings,
        nutrients={code: float(value) for code, value in row.nutrients.items()},
        saved_meal_id=row.saved_meal_id,
        ingredients=_ingredients_of(row),
        estimated=row.estimated,
        created_at=row.created_at,
    )


def _ingredients_of(row: DiaryEntryRow) -> list[Ingredient] | None:
    return [Ingredient.model_validate(item) for item in row.ingredients] if row.ingredients else None


def _scale_ingredient(item: Ingredient, factor: float) -> Ingredient:
    return item.model_copy(
        update={
            "amount_g": round(item.amount_g * factor, 1),
            "nutrients": {code: round(value * factor, 3) for code, value in item.nutrients.items()},
        }
    )


def _check_amount(amount: float) -> None:
    if not 0 < amount <= MAX_AMOUNT_G:
        raise ValidationFailedError(
            Text("The amount must be between 0 and 5000 g.", "Die Menge muss zwischen 0 und 5000 g liegen.")
        )


def _store(items: Iterable[Ingredient]) -> list[dict[str, object]]:
    return [item.model_dump(mode="json", by_alias=False) for item in items]


def meal_to_dto(row: SavedMealRow) -> SavedMeal:
    """Convert a saved meal row into the port DTO (totals of one portion)."""
    items = [Ingredient.model_validate(item) for item in row.items]
    return SavedMeal(
        id=row.id,
        name=row.name,
        items=items,
        total_g=round(sum(item.amount_g for item in items), 1),
        nutrients=add_nutrients(*(item.nutrients for item in items)),
        created_at=row.created_at,
    )


def meal_for_hour(hour: int) -> Meal:
    """Default meal for a local hour: breakfast 4-10, lunch 11-14, dinner 17-21, otherwise snack."""
    if 4 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 15:
        return "lunch"
    if 17 <= hour < 22:
        return "dinner"
    return "snack"


def pick_serving(food: Food, label: str | None) -> Serving:
    """Return the serving called ``label`` (case-insensitive) or the first one.

    Raises:
        ValidationFailedError: If the food has no (such) serving.
    """
    if not food.servings:
        raise ValidationFailedError(
            Text(
                f'"{food.name}" has no serving size - give the amount in grams.',
                f"„{food.name}“ hat keine Portionsgröße – gib die Menge in Gramm an.",
            )
        )
    if label is None:
        return food.servings[0]
    wanted = label.casefold().strip()
    for serving in food.servings:
        if serving.label.casefold() == wanted:
            return serving
    names = ", ".join(serving.label for serving in food.servings)
    raise ValidationFailedError(
        Text(
            f'"{food.name}" has no serving "{label}" (available: {names}).',
            f"„{food.name}“ hat keine Portion „{label}“ (vorhanden: {names}).",
        )
    )


def remaining(budget: Budget, totals: dict[str, float]) -> Macros:
    """Budget minus totals per macro (may be negative)."""
    return Macros(**{code: round(getattr(budget, code) - totals.get(code, 0.0), 1) for code in MACROS})


def _budget(row: BudgetRow) -> Budget:
    return Budget(kcal=row.kcal, protein=row.protein, fat=row.fat, carbs=row.carbs)


def budget_on(rows: Sequence[BudgetRow], day: date) -> Budget:
    """Return the budget valid on ``day``.

    Args:
        rows: All budget periods, oldest ``valid_from`` first.
        day: The day.

    Returns:
        The latest period starting on or before ``day``; the earliest period for days before the history starts;
        the default budget if there is no period at all.
    """
    if not rows:
        return DEFAULT_BUDGET.model_copy()
    index = bisect_right([row.valid_from for row in rows], day) - 1
    return _budget(rows[max(index, 0)])


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


class NutritionServiceImpl:
    """Food diary backed by ``nutrition_entries`` and ``nutrition_budgets``; foods come from ``foods``."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    @property
    def _foods(self) -> FoodService:
        return self._scope.service(FoodService)

    async def _changed(self, days: Iterable[date]) -> None:
        for day in sorted(set(days)):
            await self._scope.bus.publish(DiaryChanged(day=day))

    async def _row(self, entry_id: str) -> DiaryEntryRow:
        row = await self._scope.session.get(DiaryEntryRow, entry_id) if _is_uuid(entry_id) else None
        if row is None:
            raise NotFoundError(Text("This entry does not exist.", "Diesen Eintrag gibt es nicht."))
        return row

    def default_meal(self) -> Meal:
        """Meal from the user's local time of day."""
        return meal_for_hour(self._scope.clock.now().astimezone(self._scope.zone).hour)

    # Entries ---------------------------------------------------------------------------------------
    async def add_entry(self, data: EntryIn) -> DiaryEntry:
        """Log a food and publish ``nutrition.diary_changed``."""
        food = await self._foods.get(data.food_id)
        serving: Serving | None = None
        if data.servings is not None:
            serving = pick_serving(food, data.serving_label)
            amount = data.servings * serving.grams
        else:
            amount = data.amount_g or 0.0
        amount = round(amount, 1)
        _check_amount(amount)
        row = DiaryEntryRow(
            day=data.day or self._scope.today(),
            meal=data.meal or self.default_meal(),
            food_id=food.id,
            food_name=food.name,
            food_brand=food.brand,
            amount_g=amount,
            serving_label=serving.label if serving else None,
            servings=data.servings if serving else None,
            nutrients=scale_nutrients(food.nutrients, amount),
            created_at=self._scope.clock.now(),
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        await self._changed([row.day])
        return to_dto(row)

    async def _composite_parts(self, items: Sequence[IngredientIn]) -> list[Ingredient]:
        """Resolve stored foods (one query) and estimates into ingredient snapshots."""
        lookup = [item.food_id for item in items if item.food_id is not None and item.nutrients is None]
        foods = {food.id: food for food in await self._foods.get_many(lookup)} if lookup else {}
        parts: list[Ingredient] = []
        for item in items:
            amount = round(item.amount_g, 1)
            if item.nutrients is None:  # a stored food: name and nutrients from the database
                food = foods.get(item.food_id or "")
                if food is None:
                    raise NotFoundError(
                        Text(
                            "A food of this entry does not exist (any more).",
                            "Ein Lebensmittel des Eintrags gibt es nicht (mehr).",
                        )
                    )
                parts.append(
                    Ingredient(
                        food_id=food.id,
                        food_name=(item.name or food.name).strip(),
                        food_brand=item.brand if item.name else food.brand,
                        amount_g=amount,
                        nutrients=scale_nutrients(food.nutrients, amount),
                        estimated=bool(item.estimated),
                    )
                )
                continue
            parts.append(
                Ingredient(
                    food_id=item.food_id,
                    food_name=(item.name or "").strip(),
                    food_brand=item.brand,
                    amount_g=amount,
                    nutrients=complete_nutrients(item.nutrients),
                    estimated=item.food_id is None if item.estimated is None else item.estimated,
                )
            )
        return parts

    async def add_composite_entry(self, data: CompositeEntryIn) -> DiaryEntry:
        """Log a dish of stored foods and/or estimated ingredients and publish ``nutrition.diary_changed``."""
        parts = await self._composite_parts(data.ingredients)
        amount = round(sum(part.amount_g for part in parts), 1)
        _check_amount(amount)
        name = (data.name or "").strip()
        single = parts[0] if len(parts) == 1 else None
        row = DiaryEntryRow(
            day=data.day or self._scope.today(),
            meal=data.meal or self.default_meal(),
            food_id=single.food_id if single else None,
            food_name=name or (single.food_name if single else ""),
            food_brand=single.food_brand if single and not name else None,
            amount_g=amount,
            serving_label=None,
            servings=None,
            nutrients=add_nutrients(*(part.nutrients for part in parts)),
            ingredients=None if single else _store(parts),
            estimated=any(part.estimated for part in parts),
            created_at=self._scope.clock.now(),
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        await self._changed([row.day])
        return to_dto(row)

    async def update_entry(self, entry_id: str, data: EntryUpdate) -> DiaryEntry:
        """Change amount (scales the snapshot), the grams of single ingredients, meal or day of an entry."""
        row = await self._row(entry_id)
        days = [row.day]
        if data.amount_g is not None and data.amount_g != row.amount_g:
            factor = data.amount_g / row.amount_g
            row.nutrients = {code: round(float(value) * factor, 3) for code, value in row.nutrients.items()}
            if row.ingredients:
                scaled = [
                    _scale_ingredient(Ingredient.model_validate(item), factor) for item in row.ingredients
                ]
                row.ingredients = _store(scaled)
            if row.servings:
                row.servings = round(row.servings * factor, 2)
            row.amount_g = round(data.amount_g, 1)
        if data.ingredient_amounts is not None:
            self._set_ingredient_amounts(row, data.ingredient_amounts)
        if data.meal is not None:
            row.meal = data.meal
        if data.day is not None:
            row.day = data.day
            days.append(data.day)
        await self._scope.session.flush()
        await self._changed(days)
        return to_dto(row)

    @staticmethod
    def _set_ingredient_amounts(row: DiaryEntryRow, amounts: Sequence[float]) -> None:
        """Scale each ingredient to its new grams; the entry becomes their sum (no longer N portions)."""
        items = _ingredients_of(row) or []
        if len(items) != len(amounts):
            raise ValidationFailedError(
                Text(
                    "The amounts do not match the ingredients of the entry.",
                    "Die Mengen passen nicht zu den Zutaten des Eintrags.",
                )
            )
        scaled = [
            _scale_ingredient(item, round(amount, 1) / item.amount_g) if item.amount_g > 0 else item
            for item, amount in zip(items, amounts, strict=True)
        ]
        if all(new.amount_g == old.amount_g for new, old in zip(scaled, items, strict=True)):
            return
        total = round(sum(item.amount_g for item in scaled), 1)
        _check_amount(total)
        row.ingredients = _store(scaled)
        row.nutrients = add_nutrients(*(item.nutrients for item in scaled))
        row.amount_g = total
        row.servings = None
        row.serving_label = None

    async def delete_entry(self, entry_id: str) -> DiaryEntry:
        """Delete an entry and return what it was."""
        row = await self._row(entry_id)
        entry = to_dto(row)
        await self._scope.session.execute(delete(DiaryEntryRow).where(DiaryEntryRow.id == row.id))
        await self._changed([entry.day])
        return entry

    async def _entries(self, day: date, meal: Meal | None = None) -> Sequence[DiaryEntryRow]:
        query = select(DiaryEntryRow).where(DiaryEntryRow.day == day)
        if meal is not None:
            query = query.where(DiaryEntryRow.meal == meal)
        query = query.order_by(DiaryEntryRow.created_at, DiaryEntryRow.id)
        return (await self._scope.session.scalars(query)).all()

    async def get_day(self, day: date) -> DaySummary:
        """Return entries, totals, budget and remaining budget of a day."""
        entries = [to_dto(row) for row in await self._entries(day)]
        meals = [
            MealSummary(
                meal=meal,
                entries=(items := [entry for entry in entries if entry.meal == meal]),
                totals=add_nutrients(*(entry.nutrients for entry in items)),
            )
            for meal in MEALS
        ]
        totals = add_nutrients(*(entry.nutrients for entry in entries))
        budget = budget_on(await self._budget_rows(), day)
        return DaySummary(
            day=day, meals=meals, totals=totals, budget=budget, remaining=remaining(budget, totals)
        )

    async def copy_day(self, data: CopyDayIn) -> list[DiaryEntry]:
        """Copy the entries of one day to another (same meals, same snapshot)."""
        if data.source_day == data.target_day:
            raise ValidationFailedError(
                Text("Source and target day are the same.", "Quell- und Zieltag sind gleich.")
            )
        now = self._scope.clock.now()
        copies = [
            DiaryEntryRow(
                day=data.target_day,
                meal=row.meal,
                food_id=row.food_id,
                food_name=row.food_name,
                food_brand=row.food_brand,
                amount_g=row.amount_g,
                serving_label=row.serving_label,
                servings=row.servings,
                nutrients=dict(row.nutrients),
                saved_meal_id=row.saved_meal_id,
                ingredients=list(row.ingredients) if row.ingredients else None,
                estimated=row.estimated,
                created_at=now,
            )
            for row in await self._entries(data.source_day, data.meal)
        ]
        if not copies:
            return []
        self._scope.session.add_all(copies)
        await self._scope.session.flush()
        await self._changed([data.target_day])
        return [to_dto(row) for row in copies]

    async def get_range(self, start: date, end: date) -> list[DayTotals]:
        """Return totals and the then valid budget for every day from ``start`` to ``end`` (inclusive)."""
        if end < start:
            raise ValidationFailedError(
                Text(
                    "The end of the period is before its start.",
                    "Das Ende des Zeitraums liegt vor dem Anfang.",
                )
            )
        length = (end - start).days + 1
        if length > MAX_RANGE_DAYS:
            raise ValidationFailedError(
                Text(
                    f"At most {MAX_RANGE_DAYS} days at once.", f"Höchstens {MAX_RANGE_DAYS} Tage auf einmal."
                )
            )
        in_range = DiaryEntryRow.day.between(start, end)
        count_query = select(DiaryEntryRow.day, func.count()).where(in_range).group_by(DiaryEntryRow.day)
        counts: dict[date, int] = dict((await self._scope.session.execute(count_query)).all())
        nutrient = (
            func.jsonb_each_text(DiaryEntryRow.nutrients).table_valued("key", "value").lateral("nutrient")
        )
        sums = (
            await self._scope.session.execute(
                select(DiaryEntryRow.day, nutrient.c.key, func.sum(cast(nutrient.c.value, Float)))
                .select_from(DiaryEntryRow)
                .join(nutrient, true())
                .where(in_range)
                .group_by(DiaryEntryRow.day, nutrient.c.key)
            )
        ).all()
        totals: dict[date, dict[str, float]] = {}
        for day, code, value in sums:
            totals.setdefault(day, {})[code] = round(float(value), 3)
        budgets = await self._budget_rows()
        result: list[DayTotals] = []
        for offset in range(length):
            day = start + timedelta(days=offset)
            budget = budget_on(budgets, day)
            day_totals = totals.get(day, {})
            result.append(
                DayTotals(
                    day=day,
                    entry_count=counts.get(day, 0),
                    totals=day_totals,
                    budget=budget,
                    remaining=remaining(budget, day_totals),
                )
            )
        return result

    # Budget ----------------------------------------------------------------------------------------
    async def _budget_rows(self) -> Sequence[BudgetRow]:
        """All budget periods, oldest first (a handful of rows)."""
        return (await self._scope.session.scalars(select(BudgetRow).order_by(BudgetRow.valid_from))).all()

    async def get_budget(self) -> Budget:
        """Return the budget valid today (defaults until set)."""
        return budget_on(await self._budget_rows(), self._scope.today())

    async def set_budget(self, data: BudgetUpdate) -> Budget:
        """Change the budget from today on; publishes ``nutrition.diary_changed`` for today.

        Earlier days keep their budget. Several changes on one day update the same period; a change back to the
        budget before today removes today's period again (e.g. an undo).
        """
        today = self._scope.today()
        rows = await self._budget_rows()
        current = budget_on(rows, today).model_dump(by_alias=False)
        budget = Budget(**(current | data.model_dump(exclude_none=True, by_alias=False)))
        earlier = [row for row in rows if row.valid_from < today]
        row = next((row for row in rows if row.valid_from == today), None)
        if earlier and _budget(earlier[-1]) == budget:
            if row is not None:
                await self._scope.session.delete(row)
        elif row is None:
            self._scope.session.add(
                BudgetRow(
                    valid_from=today,
                    kcal=budget.kcal,
                    protein=budget.protein,
                    fat=budget.fat,
                    carbs=budget.carbs,
                )
            )
        else:
            row.kcal, row.protein, row.fat, row.carbs = budget.kcal, budget.protein, budget.fat, budget.carbs
        await self._scope.session.flush()
        await self._changed([today])
        return budget

    # Recent and frequent foods ---------------------------------------------------------------------
    async def _usages(self, ranked: Sequence[tuple[str, int]]) -> list[FoodUsage]:
        """Build usages for ``(food_id, count)`` in the given order (foods that no longer exist are skipped)."""
        if not ranked:
            return []
        ids = [food_id for food_id, _ in ranked]
        latest = (
            await self._scope.session.scalars(
                select(DiaryEntryRow)
                .where(DiaryEntryRow.food_id.in_(ids))
                .order_by(DiaryEntryRow.food_id, DiaryEntryRow.created_at.desc(), DiaryEntryRow.id.desc())
                .ext(distinct_on(DiaryEntryRow.food_id))
            )
        ).all()
        last = {row.food_id: row for row in latest}
        foods = {food.id: food for food in await self._foods.get_many(ids)}
        usages: list[FoodUsage] = []
        for food_id, count in ranked:
            food, row = foods.get(food_id), last.get(food_id)
            if food is None or row is None:
                continue
            usages.append(
                FoodUsage(
                    food=food,
                    count=count,
                    last_amount_g=row.amount_g,
                    last_serving_label=row.serving_label,
                    last_servings=row.servings,
                    last_day=row.day,
                )
            )
        return usages

    async def recent_foods(self, limit: int = 20) -> list[FoodUsage]:
        """Foods logged most recently, newest first."""
        last_logged = func.max(DiaryEntryRow.created_at)
        rows = (
            await self._scope.session.execute(
                select(DiaryEntryRow.food_id, func.count())
                .where(DiaryEntryRow.food_id.is_not(None))
                .group_by(DiaryEntryRow.food_id)
                .order_by(last_logged.desc())
                .limit(limit)
            )
        ).all()
        return await self._usages([(food_id, count) for food_id, count in rows if food_id is not None])

    async def frequent_foods(self, limit: int = 20, days: int = 90) -> list[FoodUsage]:
        """Foods logged most often in the last ``days`` days."""
        since = self._scope.today() - timedelta(days=days - 1)
        count = func.count()
        rows = (
            await self._scope.session.execute(
                select(DiaryEntryRow.food_id, count)
                .where(DiaryEntryRow.day >= since, DiaryEntryRow.food_id.is_not(None))
                .group_by(DiaryEntryRow.food_id)
                .order_by(count.desc(), func.max(DiaryEntryRow.created_at).desc())
                .limit(limit)
            )
        ).all()
        return await self._usages([(food_id, count) for food_id, count in rows if food_id is not None])

    # Saved meals -----------------------------------------------------------------------------------
    async def _meal_row(self, meal_id: str) -> SavedMealRow:
        row = await self._scope.session.get(SavedMealRow, meal_id) if _is_uuid(meal_id) else None
        if row is None:
            raise NotFoundError(Text("This meal does not exist.", "Diese Mahlzeit gibt es nicht."))
        return row

    async def _ingredients(self, data: SavedMealIn) -> list[Ingredient]:
        foods = {food.id: food for food in await self._foods.get_many([item.food_id for item in data.items])}
        result: list[Ingredient] = []
        for item in data.items:
            food = foods.get(item.food_id)
            if food is None:
                raise NotFoundError(
                    Text(
                        "A food of this meal does not exist (any more).",
                        "Ein Lebensmittel der Mahlzeit gibt es nicht (mehr).",
                    )
                )
            amount = round(item.amount_g, 1)
            result.append(
                Ingredient(
                    food_id=food.id,
                    food_name=food.name,
                    food_brand=food.brand,
                    amount_g=amount,
                    nutrients=scale_nutrients(food.nutrients, amount),
                )
            )
        return result

    async def list_meals(self) -> list[SavedMeal]:
        """Return the saved meals, sorted by name."""
        rows = (await self._scope.session.scalars(select(SavedMealRow).order_by(SavedMealRow.name))).all()
        return [meal_to_dto(row) for row in rows]

    async def get_meal(self, meal_id: str) -> SavedMeal:
        """Return one saved meal."""
        return meal_to_dto(await self._meal_row(meal_id))

    async def create_meal(self, data: SavedMealIn) -> SavedMeal:
        """Save a meal (the foods' nutrients are copied now)."""
        row = SavedMealRow(name=data.name.strip(), items=_store(await self._ingredients(data)))
        self._scope.session.add(row)
        await self._scope.session.flush()
        await self._scope.session.refresh(row)
        return meal_to_dto(row)

    async def update_meal(self, meal_id: str, data: SavedMealIn) -> SavedMeal:
        """Replace name and ingredients of a saved meal (already logged entries keep their snapshot)."""
        row = await self._meal_row(meal_id)
        row.name = data.name.strip()
        row.items = _store(await self._ingredients(data))
        await self._scope.session.flush()
        return meal_to_dto(row)

    async def delete_meal(self, meal_id: str) -> SavedMeal:
        """Delete a saved meal and return what it was (logged entries stay)."""
        row = await self._meal_row(meal_id)
        meal = meal_to_dto(row)
        await self._scope.session.execute(delete(SavedMealRow).where(SavedMealRow.id == row.id))
        return meal

    async def log_meal(self, meal_id: str, data: LogMealIn) -> DiaryEntry:
        """Log a saved meal as one entry (``portions`` × the recipe) and publish ``nutrition.diary_changed``."""
        meal = await self.get_meal(meal_id)
        items = [_scale_ingredient(item, data.portions) for item in meal.items]
        amount = round(sum(item.amount_g for item in items), 1)
        _check_amount(amount)
        row = DiaryEntryRow(
            day=data.day or self._scope.today(),
            meal=data.meal or self.default_meal(),
            food_id=None,
            food_name=meal.name,
            food_brand=None,
            amount_g=amount,
            serving_label=tr(await self._scope.language(), "portion", "Portion"),
            servings=data.portions,
            nutrients=add_nutrients(*(item.nutrients for item in items)),
            saved_meal_id=meal.id,
            ingredients=_store(items),
            estimated=any(item.estimated for item in items),
            created_at=self._scope.clock.now(),
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        await self._changed([row.day])
        return to_dto(row)

    async def explode_entry(self, entry_id: str) -> list[DiaryEntry]:
        """Replace a dish by single entries of its ingredients (same day and meal; estimates stay estimates)."""
        row = await self._row(entry_id)
        if not row.ingredients:
            raise ValidationFailedError(
                Text(
                    "Only a logged meal can be split.", "Nur eine eingetragene Mahlzeit lässt sich zerlegen."
                )
            )
        now = self._scope.clock.now()
        parts = [
            DiaryEntryRow(
                day=row.day,
                meal=row.meal,
                food_id=item.food_id,
                food_name=item.food_name,
                food_brand=item.food_brand,
                amount_g=item.amount_g,
                serving_label=None,
                servings=None,
                nutrients=dict(item.nutrients),
                estimated=item.estimated,
                created_at=now,
            )
            for item in (Ingredient.model_validate(value) for value in row.ingredients)
        ]
        await self._scope.session.execute(delete(DiaryEntryRow).where(DiaryEntryRow.id == row.id))
        self._scope.session.add_all(parts)
        await self._scope.session.flush()
        await self._changed([row.day])
        return [to_dto(part) for part in parts]

    async def meal_from_day(self, data: MealFromDayIn) -> SavedMeal:
        """Save the entries of a day's meal as a saved meal (estimates without a stored food are left out)."""
        items: list[Ingredient] = []
        for row in await self._entries(data.day, data.meal):
            if row.ingredients:
                items.extend(item for item in _ingredients_of(row) or [] if item.food_id is not None)
            elif row.food_id is not None:
                items.append(
                    Ingredient(
                        food_id=row.food_id,
                        food_name=row.food_name,
                        food_brand=row.food_brand,
                        amount_g=row.amount_g,
                        nutrients={code: float(value) for code, value in row.nutrients.items()},
                        estimated=row.estimated,
                    )
                )
        if not items:
            raise ValidationFailedError(
                Text("This meal has no entries yet.", "Diese Mahlzeit hat noch keine Einträge.")
            )
        row = SavedMealRow(name=data.name.strip(), items=_store(items))
        self._scope.session.add(row)
        await self._scope.session.flush()
        await self._scope.session.refresh(row)
        return meal_to_dto(row)
