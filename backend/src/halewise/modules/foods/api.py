# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``foods`` module (mounted at ``/api``)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.modules.foods.ports import Food, FoodIn, FoodService, NutrientInfo, nutrient_infos

router = APIRouter(
    prefix="/foods", tags=["foods"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES
)


def get_service(scope: ScopeDep) -> FoodService:
    """Return the food service of the request's scope."""
    return scope.service(FoodService)


ServiceDep = Annotated[FoodService, Depends(get_service)]


@router.get("/nutrients")
async def list_nutrients(scope: ScopeDep) -> list[NutrientInfo]:
    """The nutrient vocabulary: codes, names in the user's language, units and DGE reference values."""
    return nutrient_infos(await scope.language())


@router.get("/search")
async def search_foods(
    service: ServiceDep,
    q: Annotated[str, Query(min_length=1, max_length=100, description="Search text")],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    online: Annotated[bool, Query(description="Also ask the external food databases")] = True,
) -> list[Food]:
    """Search foods: cached and custom foods first, then Open Food Facts and USDA."""
    return await service.search(q, limit=limit, online=online)


@router.get("/barcode/{barcode}")
async def food_by_barcode(
    service: ServiceDep, barcode: Annotated[str, Path(pattern=r"^\d{8,14}$", description="EAN/UPC")]
) -> Food:
    """Look up a food by its barcode."""
    return await service.by_barcode(barcode)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_food(service: ServiceDep, data: FoodIn) -> Food:
    """Create a custom food."""
    return await service.create(data)


@router.get("/{food_id}")
async def get_food(service: ServiceDep, food_id: str) -> Food:
    """Return a stored food."""
    return await service.get(food_id)


@router.put("/{food_id}")
async def update_food(service: ServiceDep, food_id: str, data: FoodIn) -> Food:
    """Replace a custom food."""
    return await service.update(food_id, data)


@router.delete("/{food_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_food(service: ServiceDep, food_id: str) -> None:
    """Delete a custom food (diary entries keep their values)."""
    await service.delete(food_id)
