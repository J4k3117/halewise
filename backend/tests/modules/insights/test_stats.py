# SPDX-License-Identifier: AGPL-3.0-only

"""Statistics endpoints (a frozen clock in 2011 keeps the data apart from other tests in the shared database)."""

import base64
from collections.abc import AsyncIterator, Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient

from halewise.core.clock import FrozenClock
from halewise.core.config import ALL_MODULES, Settings
from halewise.core.errors import ValidationFailedError
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, build_runtime
from halewise.modules.body.ports import AssessmentIn, BodyService, PhotoIn, TrendPoint, WeightIn
from halewise.modules.body.ports import PhotoAssessment as BodyPhotoAssessment
from halewise.modules.foods.ports import FoodService, nutrient_label
from halewise.modules.insights.ports import MAX_STATS_DAYS, InsightService
from halewise.modules.insights.stats import (
    body_fat_change,
    body_weeks,
    macro_split,
    maintenance_estimate,
    micro_averages,
    nutrition_weeks,
    photo_assessment,
    relation_weeks,
    resolve_range,
    week_spans,
)
from halewise.modules.llm.adapters.fake import FakeReply, scripted
from halewise.modules.nutrition.ports import DEFAULT_BUDGET, DayTotals, EntryIn, Macros, NutritionService

TODAY = date(2011, 6, 15)  # a Wednesday
NOON = datetime(2011, 6, 15, 12, 0, tzinfo=UTC)
START = date(2011, 5, 30)  # Monday two weeks before


def _totals(day: date, kcal: float = 0, protein: float = 0, **micros: float) -> DayTotals:
    totals = {"kcal": kcal, "protein": protein, **micros} if kcal or protein or micros else {}
    budget = DEFAULT_BUDGET
    return DayTotals(
        day=day,
        entry_count=1 if totals else 0,
        totals=totals,
        budget=budget,
        remaining=Macros(
            kcal=budget.kcal - kcal, protein=budget.protein - protein, fat=budget.fat, carbs=budget.carbs
        ),
    )


def _point(day: date, kg: float, fat: float | None = None) -> TrendPoint:
    return TrendPoint(day=day, scale_kg=kg, trend_kg=kg, body_fat_pct=fat, body_fat_trend_pct=fat)


def test_maintenance_estimate() -> None:
    assert maintenance_estimate(2500, -0.5, 7) == 3050  # 0.5 kg lost in a week = 550 kcal/day deficit
    assert maintenance_estimate(2500, 0.0, 7) == 2500
    assert maintenance_estimate(3000, 0.7, 14) == 2615
    with pytest.raises(ValueError, match="positive"):
        maintenance_estimate(2500, 1.0, 0)


def test_resolve_range() -> None:
    assert resolve_range(None, None, TODAY) == (None, TODAY)
    assert resolve_range(START, date(2011, 7, 1), TODAY) == (START, TODAY)  # never after today
    with pytest.raises(ValidationFailedError):
        resolve_range(date(2011, 6, 16), None, TODAY)
    with pytest.raises(ValidationFailedError):
        resolve_range(TODAY - timedelta(days=MAX_STATS_DAYS), None, TODAY)
    assert resolve_range(TODAY - timedelta(days=MAX_STATS_DAYS - 1), None, TODAY)[0] is not None


def test_week_spans_are_clipped_to_the_range() -> None:
    assert list(week_spans(date(2011, 6, 1), TODAY)) == [
        (START, date(2011, 6, 1), date(2011, 6, 5)),
        (date(2011, 6, 6), date(2011, 6, 6), date(2011, 6, 12)),
        (date(2011, 6, 13), date(2011, 6, 13), TODAY),
    ]


def test_macro_split() -> None:
    split = macro_split(100, 200, 50)  # 400 + 800 + 450 kcal
    assert split is not None
    assert (split.protein_pct, split.carbs_pct, split.fat_pct) == (24.2, 48.5, 27.3)
    assert macro_split(0, 0, 0) is None


def test_micro_averages_count_unknown_days_as_zero() -> None:
    days = [_totals(START, 2000, 100, vitamin_c=110), _totals(START + timedelta(days=1), 2000, 100)]
    by_code = {item.code: item for item in micro_averages(days, "en")}
    assert (by_code["vitamin_c"].avg, by_code["vitamin_c"].pct, by_code["vitamin_c"].days_known) == (
        55,
        50,
        1,
    )
    assert by_code["salt"].upper_limit
    assert "kcal" not in by_code  # only nutrients with a DGE reference
    assert micro_averages([], "en") == []
    assert by_code["salt"].label == nutrient_label("salt", "en")
    assert {item.code: item.label for item in micro_averages(days, "de")}["salt"] == nutrient_label(
        "salt", "de"
    )


def test_range_errors_in_both_languages() -> None:
    with pytest.raises(ValidationFailedError) as reversed_range:
        resolve_range(date(2011, 6, 16), None, TODAY)
    assert reversed_range.value.detail == "The start of the period is after its end (or after today)."
    assert (
        reversed_range.value.detail_in("de")
        == "Der Anfang des Zeitraums liegt nach dem Ende (oder nach heute)."
    )
    with pytest.raises(ValidationFailedError) as too_long:
        resolve_range(TODAY - timedelta(days=MAX_STATS_DAYS), None, TODAY)
    assert too_long.value.detail == f"At most {MAX_STATS_DAYS} days at once."
    assert too_long.value.detail_in("de") == f"Höchstens {MAX_STATS_DAYS} Tage auf einmal."


def test_nutrition_weeks_average_only_logged_days() -> None:
    days = [_totals(START + timedelta(days=offset)) for offset in range(10)]  # Monday to the next Wednesday
    days[0] = _totals(START, 2000, 200)
    days[1] = _totals(START + timedelta(days=1), 1000, 50)
    first, second = nutrition_weeks(days)
    assert (first.week_start, first.days, first.days_logged, first.protein_goal_days) == (START, 7, 2, 1)
    assert (first.avg_kcal, first.avg_protein, first.avg_kcal_budget) == (1500, 125, DEFAULT_BUDGET.kcal)
    assert (second.days, second.days_logged, second.avg_kcal) == (3, 0, None)


def test_body_weeks_rate_and_body_fat() -> None:
    points = [
        _point(date(2011, 5, 29), 80.0),
        _point(date(2011, 6, 1), 79.8, fat=20.0),
        _point(date(2011, 6, 5), 79.5, fat=19.8),
    ]
    first, second = body_weeks(points, START, date(2011, 6, 12))
    assert (first.measurements, first.end_kg, first.change_kg, first.rate_kg_week) == (2, 79.5, -0.5, -0.5)
    assert first.body_fat_trend_pct == 19.8
    assert (second.measurements, second.change_kg, second.body_fat_trend_pct) == (0, None, None)


def test_body_fat_change_from_the_last_value_before_the_week() -> None:
    points = [
        _point(date(2011, 5, 27), 80.0, fat=20.6),
        _point(date(2011, 5, 29), 80.0),
        _point(date(2011, 6, 1), 79.8, fat=20.0),
        _point(date(2011, 6, 5), 79.5, fat=19.8),
    ]
    week = body_fat_change(points, START, date(2011, 6, 5))
    assert week is not None
    assert (week.start_pct, week.end_pct, week.change_pct) == (20.6, 19.8, -0.8)
    alone = body_fat_change(points[1:3], START, date(2011, 6, 5))
    assert alone is not None
    assert (alone.start_pct, alone.end_pct, alone.change_pct) == (20.0, 20.0, None)
    assert body_fat_change(points, date(2011, 6, 6), date(2011, 6, 12)) is None


def test_photo_assessment_maps_the_codes_and_orders_the_range() -> None:
    item = BodyPhotoAssessment(
        id="a",
        day=TODAY,
        reference_day=START,
        kfa_von=19,
        kfa_bis=16.5,
        richtung="schlechter",
        empfehlung="aufbau",
        begruendung="Mehr Fett am Bauch.",
        created_at=NOON,
    )
    result = photo_assessment(item)
    assert (result.day, result.reference_day) == (TODAY, START)
    assert (result.body_fat_from_pct, result.body_fat_to_pct) == (16.5, 19)
    assert (result.direction, result.recommendation, result.reason) == (
        "worse",
        "bulk",
        "Mehr Fett am Bauch.",
    )
    for richtung, direction in (("besser", "better"), ("gleich", "same")):
        assert photo_assessment(item.model_copy(update={"richtung": richtung})).direction == direction
    for empfehlung, recommendation in (
        ("diaet_weiter", "continue_cut"),
        ("halten", "maintain"),
        ("recomp", "recomp"),
    ):
        assert (
            photo_assessment(item.model_copy(update={"empfehlung": empfehlung})).recommendation
            == recommendation
        )


def test_relation_weeks_need_enough_logged_days() -> None:
    days = [_totals(START + timedelta(days=offset), 2500, 150) for offset in range(14)]
    days[7:11] = [_totals(START + timedelta(days=offset)) for offset in range(7, 11)]  # second week: 3 logged
    points = [
        _point(date(2011, 5, 29), 80.0),
        _point(date(2011, 6, 5), 79.5),
        _point(date(2011, 6, 12), 79.5),
    ]
    first, second = relation_weeks(days, points, START, date(2011, 6, 12))
    assert (first.days_logged, first.avg_kcal, first.change_kg, first.trend_days) == (7, 2500, -0.5, 7)
    assert first.maintenance_kcal == 3050
    assert (second.days_logged, second.trend_days, second.maintenance_kcal) == (3, 7, None)


@pytest.fixture
async def frozen_runtime(make_settings: Callable[..., Settings], database_url: str) -> AsyncIterator[Runtime]:
    specs = load_modules(ALL_MODULES)
    import_adapter_modules(specs)
    runtime = build_runtime(make_settings(database_url=database_url), specs, clock=FrozenClock(NOON))
    try:
        yield runtime
    finally:
        await runtime.aclose()


async def test_stats_of_nutrition_body_and_relations(frozen_runtime: Runtime) -> None:
    async with frozen_runtime.scope() as scope:
        body = scope.service(BodyService)
        for offset in range(24):  # 2011-05-23 to today, 0.1 kg less every day
            day = date(2011, 5, 23) + timedelta(days=offset)
            measured = datetime(day.year, day.month, day.day, 7, tzinfo=UTC)
            await body.add_weight(WeightIn(weight_kg=round(85.0 - offset * 0.1, 1), measured_at=measured))
        jpeg = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x01" * 16).decode()
        for pose in ("front", "side"):
            await body.add_photo(PhotoIn(pose=pose, image=jpeg, day=date(2011, 6, 8)))
        skyr = (await scope.service(FoodService).search("Skyr"))[0]
        nutrition = scope.service(NutritionService)
        for offset in range(8):  # 2011-06-06 to 2011-06-13
            await nutrition.add_entry(
                EntryIn(food_id=skyr.id, day=date(2011, 6, 6) + timedelta(days=offset), amount_g=500)
            )

    async with frozen_runtime.scope() as scope:  # the photo files are stored on commit
        answer = {
            "kfaVon": 20,
            "kfaBis": 22,
            "richtung": "gleich",
            "empfehlung": "halten",
            "begruendung": "Wie vorher.",
        }
        with scripted(FakeReply(data=answer)):
            await scope.service(BodyService).assess_photos(AssessmentIn(day=date(2011, 6, 8)))

    async with frozen_runtime.scope() as scope:
        insights = scope.service(InsightService)
        food = await insights.nutrition_stats(START)
        everything = await insights.nutrition_stats()
        weight = await insights.body_stats(START)
        all_weight = await insights.body_stats()
        relations = await insights.relation_stats(START)
        trend = {point.day: point.trend_kg for point in await scope.service(BodyService).trend()}
        day_kcal = (await scope.service(NutritionService).get_day(date(2011, 6, 6))).totals["kcal"]
        with pytest.raises(ValidationFailedError):
            await insights.body_stats(date(2011, 6, 16))

    assert (food.start, food.end, food.days_total, food.days_logged) == (START, TODAY, 17, 8)
    assert [(week.week_start, week.days, week.days_logged) for week in food.weeks] == [
        (START, 7, 0),
        (date(2011, 6, 6), 7, 7),
        (date(2011, 6, 13), 3, 1),
    ]
    assert len(food.days) == 17
    assert food.avg_kcal == round(day_kcal)
    assert food.macro_split is not None
    assert food.budget_split is not None
    assert food.micros
    assert all(item.reference > 0 for item in food.micros)
    assert any(item.food_id == skyr.id and item.count >= 8 for item in food.top_foods)
    assert (everything.start, everything.days_logged) == (date(2011, 6, 6), 8)  # from the first logged day

    assert (weight.start, weight.end, weight.measurements) == (START, TODAY, 17)
    assert len(weight.weeks) == 3
    assert weight.start_kg == trend[START]
    assert weight.change_kg == round(trend[TODAY] - trend[START], 2)
    assert weight.rate_kg_week is not None
    assert weight.rate_kg_week < 0
    assert weight.weeks[0].change_kg == round(trend[date(2011, 6, 5)] - trend[date(2011, 5, 29)], 2)
    assert weight.photo_days == [date(2011, 6, 8)]
    assert weight.photo_assessments is not None
    [assessment] = weight.photo_assessments
    assert (assessment.day, assessment.direction, assessment.recommendation) == (
        date(2011, 6, 8),
        "same",
        "maintain",
    )
    assert (assessment.body_fat_from_pct, assessment.body_fat_to_pct) == (20, 22)
    assert (all_weight.start, all_weight.measurements) == (date(2011, 5, 23), 24)

    assert (relations.start, relations.days_logged, len(relations.days), len(relations.weeks)) == (
        START,
        8,
        17,
        3,
    )
    first, second, third = relations.weeks
    assert (first.maintenance_kcal, third.maintenance_kcal) == (None, None)  # 0 and 1 logged days
    change = trend[date(2011, 6, 12)] - trend[date(2011, 6, 5)]
    assert second.trend_days == 7
    assert second.maintenance_kcal == round(round(day_kcal) - change * 7700 / 7)
    overall = trend[TODAY] - trend[date(2011, 5, 29)]
    assert relations.trend_days == 17
    assert relations.maintenance_kcal == round(round(day_kcal) - overall * 7700 / 17)
    assert relations.days[0].kcal is None
    assert relations.days[7].kcal == round(day_kcal)
    assert relations.days[0].trend_kg == trend[START]


async def test_stats_without_other_modules(make_settings: Callable[..., Settings], database_url: str) -> None:
    specs = load_modules(["settings", "insights"])
    runtime = build_runtime(make_settings(database_url=database_url), specs, clock=FrozenClock(NOON))
    try:
        async with runtime.scope() as scope:
            insights = scope.service(InsightService)
            food = await insights.nutrition_stats()
            weight = await insights.body_stats(START)
            relations = await insights.relation_stats()
    finally:
        await runtime.aclose()
    assert (food.start, food.days, food.top_foods, food.budget_split) == (TODAY, [], [], None)
    assert (weight.measurements, weight.days, len(weight.weeks)) == (0, [], 3)
    assert weight.photo_assessments is None
    assert (relations.start, relations.maintenance_kcal, relations.days) == (TODAY, None, [])


async def test_api_stats(client: AsyncClient) -> None:
    for part in ("nutrition", "body", "relations"):
        response = await client.get(
            f"/api/insights/stats/{part}", params={"from": "2011-05-30", "to": "2011-06-15"}
        )
        assert response.status_code == 200, response.text
        assert (response.json()["start"], response.json()["end"]) == ("2011-05-30", "2011-06-15")
        assert "weeks" in response.json()
    swapped = await client.get("/api/insights/stats/body", params={"from": "2011-06-15", "to": "2011-05-30"})
    assert swapped.status_code == 422
    assert (await client.get("/api/insights/stats/nutrition", params={"from": "kein-datum"})).status_code in (
        400,
        422,
    )
