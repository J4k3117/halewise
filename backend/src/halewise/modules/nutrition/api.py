# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``nutrition`` module (mounted at ``/api``)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.modules.nutrition.ports import (
    Budget,
    BudgetUpdate,
    ComponentEstimateIn,
    CompositeEntryIn,
    CopyDayIn,
    DaySummary,
    DayTotals,
    DiaryEntry,
    EntryIn,
    EntryUpdate,
    FoodUsage,
    LogMealIn,
    MealFromDayIn,
    MealPhotoService,
    NutritionService,
    PhotoComponent,
    PhotoEstimate,
    PhotoEstimateIn,
    PhotoRefineIn,
    SavedMeal,
    SavedMealIn,
)

router = APIRouter(
    prefix="/nutrition",
    tags=["nutrition"],
    generate_unique_id_function=operation_id,
    responses=PROBLEM_RESPONSES,
)


def get_service(scope: ScopeDep) -> NutritionService:
    """Return the nutrition service of the request's scope."""
    return scope.service(NutritionService)


ServiceDep = Annotated[NutritionService, Depends(get_service)]


def get_photo_service(scope: ScopeDep) -> MealPhotoService:
    """Return the meal photo service of the request's scope."""
    return scope.service(MealPhotoService)


PhotoDep = Annotated[MealPhotoService, Depends(get_photo_service)]


@router.get("/days")
async def get_range(
    service: ServiceDep,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
) -> list[DayTotals]:
    """Totals and the then valid budget for every day from ``from`` to ``to`` (inclusive, at most two years)."""
    return await service.get_range(start, end)


@router.get("/days/{day}")
async def get_day(service: ServiceDep, day: date) -> DaySummary:
    """Entries per meal, totals, budget and remaining budget of a day."""
    return await service.get_day(day)


@router.post("/days/copy", status_code=status.HTTP_201_CREATED)
async def copy_day(service: ServiceDep, data: CopyDayIn) -> list[DiaryEntry]:
    """Copy the entries of one day to another (e.g. yesterday to today)."""
    return await service.copy_day(data)


@router.post("/entries", status_code=status.HTTP_201_CREATED)
async def add_entry(service: ServiceDep, data: EntryIn) -> DiaryEntry:
    """Log a food (amount in grams or servings)."""
    return await service.add_entry(data)


@router.post("/entries/composite", status_code=status.HTTP_201_CREATED)
async def add_composite_entry(service: ServiceDep, data: CompositeEntryIn) -> DiaryEntry:
    """Log a dish of stored foods and/or estimated ingredients (e.g. from a photo) as one entry."""
    return await service.add_composite_entry(data)


@router.patch("/entries/{entry_id}")
async def update_entry(service: ServiceDep, entry_id: str, data: EntryUpdate) -> DiaryEntry:
    """Change amount (or the grams of single ingredients), meal or day of an entry."""
    return await service.update_entry(entry_id, data)


@router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_entry(service: ServiceDep, entry_id: str) -> None:
    """Delete an entry."""
    await service.delete_entry(entry_id)


@router.post("/entries/{entry_id}/explode")
async def explode_entry(service: ServiceDep, entry_id: str) -> list[DiaryEntry]:
    """Replace a dish (logged meal or composite entry) by single entries of its ingredients."""
    return await service.explode_entry(entry_id)


@router.get("/meals")
async def list_meals(service: ServiceDep) -> list[SavedMeal]:
    """Saved meals, sorted by name."""
    return await service.list_meals()


@router.post("/meals", status_code=status.HTTP_201_CREATED)
async def create_meal(service: ServiceDep, data: SavedMealIn) -> SavedMeal:
    """Save a meal (ingredients with grams for one portion)."""
    return await service.create_meal(data)


@router.post("/meals/from-day", status_code=status.HTTP_201_CREATED)
async def meal_from_day(service: ServiceDep, data: MealFromDayIn) -> SavedMeal:
    """Save the entries of a day's meal as a saved meal."""
    return await service.meal_from_day(data)


@router.get("/meals/{meal_id}")
async def get_meal(service: ServiceDep, meal_id: str) -> SavedMeal:
    """One saved meal."""
    return await service.get_meal(meal_id)


@router.put("/meals/{meal_id}")
async def update_meal(service: ServiceDep, meal_id: str, data: SavedMealIn) -> SavedMeal:
    """Replace name and ingredients of a saved meal."""
    return await service.update_meal(meal_id, data)


@router.delete("/meals/{meal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meal(service: ServiceDep, meal_id: str) -> None:
    """Delete a saved meal (logged entries stay)."""
    await service.delete_meal(meal_id)


@router.post("/meals/{meal_id}/log", status_code=status.HTTP_201_CREATED)
async def log_meal(service: ServiceDep, meal_id: str, data: LogMealIn) -> DiaryEntry:
    """Log a saved meal as one entry (portions × the recipe)."""
    return await service.log_meal(meal_id, data)


@router.get("/budget")
async def get_budget(service: ServiceDep) -> Budget:
    """The daily budget (kcal and macros)."""
    return await service.get_budget()


@router.put("/budget")
async def set_budget(service: ServiceDep, data: BudgetUpdate) -> Budget:
    """Change the daily budget (omitted fields stay)."""
    return await service.set_budget(data)


@router.get("/foods/recent")
async def recent_foods(
    service: ServiceDep, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> list[FoodUsage]:
    """Foods logged most recently."""
    return await service.recent_foods(limit)


@router.get("/foods/frequent")
async def frequent_foods(
    service: ServiceDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    days: Annotated[int, Query(ge=1, le=365)] = 90,
) -> list[FoodUsage]:
    """Foods logged most often in the last days."""
    return await service.frequent_foods(limit, days)


@router.post("/photo/estimate")
async def estimate_photo(photos: PhotoDep, data: PhotoEstimateIn) -> PhotoEstimate:
    """Estimate a dish from a photo: name, components (grams, nutrients, confidence), totals. Nothing is stored."""
    return await photos.estimate(data)


@router.post("/photo/refine")
async def refine_photo(photos: PhotoDep, data: PhotoRefineIn) -> PhotoEstimate:
    """Estimate again from the current components and a hint (the photo is optional). Nothing is stored."""
    return await photos.refine(data)


@router.post("/photo/component")
async def estimate_component(photos: PhotoDep, data: ComponentEstimateIn) -> PhotoComponent:
    """Estimate one ingredient from free text, e.g. "1 tbsp olive oil" (for "+ Ingredient"). Nothing is stored."""
    return await photos.estimate_component(data)
