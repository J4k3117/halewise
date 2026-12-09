# SPDX-License-Identifier: AGPL-3.0-only

import uuid

import pytest

from halewise.contracts.events import ExerciseDeleted
from halewise.core.errors import ConflictError, NotFoundError, ValidationFailedError
from halewise.core.runtime import Runtime
from halewise.modules.exercises.ports import ExerciseIn, ExerciseService, ExerciseUpdate
from halewise.modules.exercises.search import normalize
from halewise.modules.exercises.seed import seed_exercises


@pytest.fixture
async def seeded(runtime: Runtime) -> Runtime:
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
    return runtime


def unique(name: str) -> str:
    return f"{name} {uuid.uuid4().hex[:6]}"


async def test_search_is_case_and_umlaut_insensitive(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(ExerciseService)
        found = await service.list_exercises("schraegbankdruecken kurzhantel")
        typo = await service.search("Bankdrüken", limit=1)
    assert found[0].name == "Incline Dumbbell Press"
    assert typo[0].name == "Bench Press"


async def test_built_in_names_follow_the_language(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(ExerciseService)
        english = await service.search("Lat Pulldown", limit=1)
        german_query = await service.search("Latziehen", limit=1)
        scope.use_language("de")
        german = await service.search("Latziehen", limit=1)
        english_query = await service.list_exercises("lat pulldown", limit=1)
        same = await service.get(english[0].id)
    assert english[0].name == german_query[0].name == "Lat Pulldown"
    assert german[0].name == english_query[0].name == same.name == "Latziehen"
    assert english[0].id == german[0].id == english_query[0].id


async def test_lists_are_sorted_by_the_displayed_name(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(ExerciseService)
        english = [item.name for item in await service.by_group("calves")]
        scope.use_language("de")
        german = [item.name for item in await service.by_group("calves")]
    assert english == sorted(english, key=normalize)
    assert german == sorted(german, key=normalize)
    assert "Jump Rope" in english
    assert "Seilspringen" in german


async def test_by_group_and_by_ids(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(ExerciseService)
        calves = await service.by_group("calves")
        picked = await service.by_ids([calves[1].id, "not-a-uuid", calves[0].id, str(uuid.uuid4())])
    assert calves
    assert all(exercise.primary_group == "calves" for exercise in calves)
    assert [exercise.id for exercise in picked] == [calves[1].id, calves[0].id]


async def test_custom_exercise_lifecycle_publishes_deleted_event(seeded: Runtime) -> None:
    name = unique("Zercher Squat")
    async with seeded.scope() as scope:
        created = await scope.service(ExerciseService).create(
            ExerciseIn(
                name=f"  {name} ", primary_group="quads", secondary_groups=["quads", "glutes", "glutes"]
            )
        )
    assert created.custom
    assert created.name == name
    assert created.secondary_groups == ["glutes"]

    async with seeded.scope() as scope:
        renamed = await scope.service(ExerciseService).update(created.id, ExerciseUpdate(name=name + " eng"))
    assert renamed.name == name + " eng"

    async with seeded.events.listen() as queue:
        async with seeded.scope() as scope:
            await scope.service(ExerciseService).delete(created.id)
        event = queue.get_nowait()
    assert event == ExerciseDeleted(exercise_id=created.id)

    async with seeded.scope() as scope:
        with pytest.raises(NotFoundError):
            await scope.service(ExerciseService).get(created.id)


async def test_duplicate_names_are_rejected(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        with pytest.raises(ConflictError) as german_name:
            await scope.service(ExerciseService).create(ExerciseIn(name="latziehen", primary_group="back"))
        scope.use_language("de")
        with pytest.raises(ConflictError) as english_name:
            await scope.service(ExerciseService).create(ExerciseIn(name="LAT pulldown", primary_group="back"))
    assert german_name.value.detail == 'The exercise "Lat Pulldown" already exists.'
    assert english_name.value.detail_in("de") == "Die Übung „Latziehen“ gibt es schon."


async def test_built_in_exercises_cannot_be_changed_or_deleted(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(ExerciseService)
        built_in = (await service.list_exercises("Latziehen", limit=1))[0]
        with pytest.raises(ValidationFailedError):
            await service.delete(built_in.id)
        with pytest.raises(ValidationFailedError):
            await service.update(built_in.id, ExerciseUpdate(name="Lat"))
