# SPDX-License-Identifier: AGPL-3.0-only

from sqlalchemy import func, select

from halewise.core.runtime import Runtime
from halewise.modules.exercises.models import ExercisesExercise
from halewise.modules.exercises.ports import MUSCLE_GROUPS
from halewise.modules.exercises.search import normalize
from halewise.modules.exercises.seed import ENGLISH_NAMES, SEED_EXERCISES, seed_exercises


def test_library_has_about_150_to_200_unique_exercises() -> None:
    assert 140 <= len(SEED_EXERCISES) <= 200
    assert len({item.slug for item in SEED_EXERCISES}) == len(SEED_EXERCISES)
    assert len({normalize(item.name) for item in SEED_EXERCISES}) == len(SEED_EXERCISES)


def test_every_exercise_has_a_unique_english_name() -> None:
    assert set(ENGLISH_NAMES) == {item.slug for item in SEED_EXERCISES}
    assert len({normalize(item.name_en) for item in SEED_EXERCISES}) == len(SEED_EXERCISES)
    german = {normalize(item.name): item.slug for item in SEED_EXERCISES}
    for item in SEED_EXERCISES:
        assert german.get(normalize(item.name_en), item.slug) == item.slug, item.slug
    by_slug = {item.slug: item for item in SEED_EXERCISES}
    assert by_slug["bankdruecken"].name_in("en") == "Bench Press"
    assert by_slug["bankdruecken"].name_in("de") == "Bankdrücken"
    assert by_slug["latziehen"].name_en == "Lat Pulldown"
    assert by_slug["schraegbankdruecken-kurzhantel"].name_en == "Incline Dumbbell Press"


def test_every_muscle_group_has_exercises_and_groups_are_consistent() -> None:
    primaries = {item.primary for item in SEED_EXERCISES}
    assert primaries == set(MUSCLE_GROUPS)
    for item in SEED_EXERCISES:
        assert item.primary not in item.secondary, item.slug
        assert len(set(item.secondary)) == len(item.secondary), item.slug


def test_common_exercises_are_included() -> None:
    names = {item.name for item in SEED_EXERCISES}
    for name in ("Bankdrücken", "Latziehen", "Kniebeuge", "Rumänisches Kreuzheben", "Beinpresse", "Crunches"):
        assert name in names


async def test_seeding_is_idempotent(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
    async with runtime.scope() as scope:
        first = await scope.session.scalar(
            select(ExercisesExercise.id).where(ExercisesExercise.slug == "latziehen")
        )
        await seed_exercises(scope.session)
    async with runtime.scope() as scope:
        count = await scope.session.scalar(
            select(func.count()).select_from(ExercisesExercise).where(ExercisesExercise.custom.is_(False))
        )
        again = await scope.session.scalar(
            select(ExercisesExercise.id).where(ExercisesExercise.slug == "latziehen")
        )
    assert count == len(SEED_EXERCISES)
    assert again == first


def test_library_uses_the_finer_muscle_groups() -> None:
    by_slug = {item.slug: item for item in SEED_EXERCISES}
    assert by_slug["adduktoren-maschine"].primary == "adductors"
    assert by_slug["seitheben-kabel"].primary == "side_delts"
    assert by_slug["reverse-butterfly-maschine"].primary == "rear_delts"
    assert by_slug["hyperextensions"].primary == "lower_back"
    assert by_slug["latziehen-eng"].primary == "back"
    assert by_slug["brustgestuetztes-rudern"].primary == "upper_back"
    assert "lower_back" in by_slug["rumaenisches-kreuzheben"].secondary
    assert all(item.primary not in item.secondary for item in SEED_EXERCISES)
