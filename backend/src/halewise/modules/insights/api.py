# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``insights`` module (mounted at ``/api``)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.modules.insights.ports import (
    BodyStats,
    Dashboard,
    InsightService,
    NutritionStats,
    RelationStats,
    Today,
    WeekReview,
)

router = APIRouter(
    prefix="/insights",
    tags=["insights"],
    generate_unique_id_function=operation_id,
    responses=PROBLEM_RESPONSES,
)


def get_service(scope: ScopeDep) -> InsightService:
    """Return the insight service of the request's scope."""
    return scope.service(InsightService)


ServiceDep = Annotated[InsightService, Depends(get_service)]


@router.get("/today")
async def today(service: ServiceDep) -> Today:
    """Start page: day balance, next routine, open workout, trend weight."""
    return await service.today()


@router.get("/dashboard")
async def dashboard(service: ServiceDep) -> Dashboard:
    """Dashboard: today plus volume per muscle group and nutrition of this week (Monday to today), weight trend."""
    return await service.dashboard()


@router.get("/week")
async def week(service: ServiceDep, start: Annotated[date | None, Query()] = None) -> WeekReview:
    """One week, Monday to Sunday: training, nutrition and weight (``start``: any day of it, default this week)."""
    return await service.week_review(start)


FromQuery = Annotated[date | None, Query(alias="from", description="First day; omitted = everything.")]
ToQuery = Annotated[date | None, Query(alias="to", description="Last day; default and at most today.")]


@router.get("/stats/nutrition")
async def nutrition_stats(
    service: ServiceDep, start: FromQuery = None, end: ToQuery = None
) -> NutritionStats:
    """Statistics page, nutrition: kcal against budget per day and week, protein goal, macros, micros, top foods."""
    return await service.nutrition_stats(start, end)


@router.get("/stats/body")
async def body_stats(service: ServiceDep, start: FromQuery = None, end: ToQuery = None) -> BodyStats:
    """Statistics page, body: scale and trend per day, weekly rates, body fat trend of the scale."""
    return await service.body_stats(start, end)


@router.get("/stats/relations")
async def relation_stats(service: ServiceDep, start: FromQuery = None, end: ToQuery = None) -> RelationStats:
    """Statistics page, relations: intake against trend weight and the actual maintenance per week."""
    return await service.relation_stats(start, end)
