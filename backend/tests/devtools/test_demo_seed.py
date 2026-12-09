# SPDX-License-Identifier: AGPL-3.0-only

"""The demo seed: deterministic plan, drawn silhouettes and a short seed into a fresh database."""

import os
import struct
import uuid
from collections import Counter
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.pool import NullPool

from halewise.core.config import ALL_MODULES, Settings, load_settings
from halewise.core.db import create_all, create_engine
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import build_runtime, module_tables
from halewise.devtools.demo.plan import END_KG, START_KG, budget_on, nutrient_of, plan_demo
from halewise.devtools.demo.seed import DatabaseNotEmptyError, run_demo_seed
from halewise.devtools.demo.silhouette import HEIGHT, WIDTH, render_png, render_svg, scene
from halewise.modules.body.ports import BodyService
from halewise.modules.coach.ports import CoachService
from halewise.modules.nutrition.ports import NutritionService
from halewise.modules.settings.ports import SettingsService
from halewise.modules.training.ports import TrainingService

ZONE = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 11, 15, 21, 0, tzinfo=UTC)
"""A Sunday evening (22:00 in Berlin), after the weekly review time."""
TODAY = date(2026, 11, 15)


# --------------------------------------------------------------------------------------------------
# Plan (no database)
# --------------------------------------------------------------------------------------------------
def test_plan_is_deterministic_and_relative_to_today() -> None:
    first = plan_demo(TODAY, ZONE, days=60, seed=7)
    again = plan_demo(TODAY, ZONE, days=60, seed=7)
    other = plan_demo(TODAY, ZONE, days=60, seed=8)
    assert first == again
    assert first != other
    assert first[-1].day == TODAY
    assert first[0].day == TODAY - timedelta(days=59)


@pytest.mark.parametrize("offset", range(14))
def test_today_is_always_a_fully_planned_day(offset: int) -> None:
    today = TODAY + timedelta(days=offset)
    last = plan_demo(today, ZONE)[-1]
    assert last.day == today
    assert {meal.meal for meal in last.meals} >= {"breakfast", "lunch", "dinner"}


def test_full_plan_tells_a_six_month_cut() -> None:
    plan = plan_demo(TODAY, ZONE)
    weights = [day.weight for day in plan if day.weight is not None]
    assert 0.75 * len(plan) < len(weights) < 0.92 * len(plan)  # missed days and a holiday week
    assert START_KG - 1 < sum(w.kg for w in weights[:7]) / 7 < START_KG + 1.5
    assert END_KG - 1 < sum(w.kg for w in weights[-7:]) / 7 < END_KG + 1
    assert all(18 < w.body_fat < 31 for w in weights if w.body_fat is not None)
    logged = [day for day in plan if day.meals]
    assert 0.78 < len(logged) / len(plan) < 0.9
    assert {meal.meal for day in logged for meal in day.meals} == {"breakfast", "lunch", "dinner", "snack"}
    protein_days = [nutrient_of(day.meals, "protein") >= budget_on(day.design_day).protein for day in logged]
    assert 0.6 < sum(protein_days) / len(logged) < 0.85  # the protein goal is reached on most, not all days
    assert all(1500 < nutrient_of(day.meals, "kcal") < 2900 for day in logged if len(day.meals) > 2)
    workouts = [day.workout for day in plan if day.workout is not None]
    assert 3.0 <= len(workouts) / (len(plan) / 7) <= 4.0
    assert len({workout.routine for workout in workouts}) == 4
    bench = [w.sets[0][-1].weight_kg for w in workouts if w.routine == 0]
    assert bench[-1] > bench[0]  # double progression moved the weight up
    photos = [day.photos for day in plan if day.photos is not None]
    assert 12 <= len(photos) <= 26
    assert photos[0].fat > 0.95 > 0.05 > photos[-1].fat
    assert [day.budget.kcal for day in plan if day.budget is not None] == [2250, 2100]
    assert sum(day.review_at is not None for day in plan) == 6


def test_silhouettes_are_deterministic_pngs_and_get_leaner() -> None:
    heavy = render_png(scene("front", 1.0))
    assert heavy == render_png(scene("front", 1.0))
    assert heavy.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack(">II", heavy[16:24]) == (WIDTH, HEIGHT)
    assert len(heavy) < 40_000
    assert render_png(scene("side", 0.0)) != render_png(scene("side", 1.0))
    svg = render_svg(scene("side", 0.5))
    assert svg.startswith("<svg")
    assert svg.count("<path") == 3


# --------------------------------------------------------------------------------------------------
# Seed into a fresh database
# --------------------------------------------------------------------------------------------------
@pytest.fixture
async def empty_database(database_url: str) -> AsyncIterator[str]:
    """A fresh database with all tables (the shared test database holds other tests' rows)."""
    server = make_url(os.environ.get("HALEWISE_TEST_DATABASE_URL", database_url)).set(database="postgres")
    name = f"halewise_demo_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    admin = create_engine(
        server.render_as_string(hide_password=False), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with admin.connect() as conn:
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    url = server.set(database=name).render_as_string(hide_password=False)
    engine = create_engine(url, poolclass=NullPool)
    try:
        await create_all(engine, tables=module_tables(load_modules(ALL_MODULES)))
    finally:
        await engine.dispose()
    try:
        yield url
    finally:
        async with admin.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.dispose()


def demo_settings(url: str, data_dir: Path) -> Settings:
    return load_settings(profile="demo", database_url=url, data_dir=data_dir, db_auto_create=False)


async def test_seed_fills_an_empty_database_through_the_services(empty_database: str, tmp_path: Path) -> None:
    settings = demo_settings(empty_database, tmp_path / "data")
    summary = await run_demo_seed(settings, days=28, now=NOW)

    assert summary is not None
    assert (summary.first_day, summary.last_day) == (TODAY - timedelta(days=27), TODAY)
    assert 20 <= summary.weights <= 28
    assert 20 <= summary.diary_days <= 27
    assert summary.workouts >= 10
    assert summary.photos >= 4
    assert summary.assessments >= 1
    assert summary.reviews == 4

    modules = load_modules(ALL_MODULES)
    import_adapter_modules(modules)
    runtime = build_runtime(settings, modules)
    try:
        async with runtime.scope() as scope:
            assert (await scope.service(SettingsService).get()).language == "en"
            body = scope.service(BodyService)
            weights = await body.list_weights()
            assert len(weights) == summary.weights
            assert all(80 < w.weight_kg < 90 for w in weights)
            assert all(w.day <= TODAY for w in weights)
            photos = await body.list_photos()
            assert Counter(photo.pose for photo in photos) == {
                "front": len(photos) // 2,
                "side": len(photos) // 2,
            }
            assert {photo.media_type for photo in photos} == {"image/png"}
            assessment = await body.latest_assessment()
            assert assessment is not None
            assert assessment.kfa_von < assessment.kfa_bis
            assert "the" in assessment.begruendung.lower().split()  # English text

            nutrition = scope.service(NutritionService)
            days = await nutrition.get_range(summary.first_day, TODAY)
            assert sum(day.entry_count for day in days) == summary.entries
            logged = [day for day in days if day.entry_count]
            average = sum(day.totals["kcal"] for day in logged) / len(logged)
            assert 1600 < average < 2700
            assert (await nutrition.get_budget()).kcal == 2100
            assert len(await nutrition.list_meals()) == summary.saved_meals == 4

            training = scope.service(TrainingService)
            plan = await training.active_plan()
            assert plan is not None
            assert [r.name for r in plan.routines] == [
                "Upper A",
                "Lower A",
                "Upper B",
                "Lower B",
            ]
            workouts = await training.list_workouts(limit=100)
            assert len(workouts) == summary.workouts
            assert all(w.finished_at is not None and w.done_sets > 0 for w in workouts)
            trained = await training.trained_exercises()
            assert any(item.exercise_name == "Bench Press" for item in trained)

            coach = scope.service(CoachService)
            review = await coach.latest_review()
            assert review is not None
            assert review.week == "2026-W46"
            assert review.summary
            assert review.read_at is None
    finally:
        await runtime.aclose()

    with pytest.raises(DatabaseNotEmptyError):
        await run_demo_seed(settings, days=28, now=NOW)
    assert await run_demo_seed(settings, days=28, now=NOW, if_empty=True) is None


async def test_seed_in_german_uses_german_names_and_texts(empty_database: str, tmp_path: Path) -> None:
    settings = demo_settings(empty_database, tmp_path / "data")
    summary = await run_demo_seed(settings, days=14, now=NOW, language="de")
    assert summary is not None

    modules = load_modules(ALL_MODULES)
    import_adapter_modules(modules)
    runtime = build_runtime(settings, modules)
    try:
        async with runtime.scope() as scope:
            assert (await scope.service(SettingsService).get()).language == "de"
            plan = await scope.service(TrainingService).active_plan()
            assert plan is not None
            assert plan.routines[0].name == "Oberkörper A"
            assert plan.routines[0].exercises[0].exercise_name == "Bankdrücken"
            meals = await scope.service(NutritionService).list_meals()
            assert "Joghurt-Bowl" in {meal.name for meal in meals}
            review = await scope.service(CoachService).latest_review()
            assert review is not None
            assert "Trendgewicht" in review.summary or "Woche" in review.summary
    finally:
        await runtime.aclose()
