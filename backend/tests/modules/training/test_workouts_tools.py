# SPDX-License-Identifier: AGPL-3.0-only

import uuid

import pytest

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError
from halewise.core.runtime import Runtime
from halewise.modules.exercises.ports import ExerciseIn, ExerciseService
from halewise.modules.training.ports import TrainingService


async def call(runtime: Runtime, tool: str, /, **arguments: object) -> ToolResult:
    async with runtime.scope() as scope:
        return await runtime.tools.call(scope, ToolCall(name=tool, arguments=arguments))


async def finish_open_workouts(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        service = scope.service(TrainingService)
        while (workout := await service.open_workout()) is not None:
            await service.finish_workout(workout.id)


async def test_log_set_starts_a_workout_and_undo_removes_it(seeded: Runtime) -> None:
    name = f"Latziehen breit {uuid.uuid4().hex[:6]}"
    async with seeded.scope() as scope:
        await scope.service(ExerciseService).create(ExerciseIn(name=name, primary_group="back"))
    await finish_open_workouts(seeded)

    result = await call(seeded, "training_log_set", exercise=name, sets=3, reps=10, weight_kg=55)
    assert result.summary == f"{name}: 3×10 @ 55 kg logged (new workout)"
    assert result.data["workoutCreated"] is True
    assert len(result.data["setIds"]) == 3
    workout_id = result.data["workoutId"]
    assert result.link == f"/training/workout/{workout_id}"

    more = await call(seeded, "training_log_set", exercise=name, reps=8, weight_kg=60)
    assert more.data["workoutId"] == workout_id
    assert more.data["workoutCreated"] is False
    async with seeded.scope() as scope:
        workout = await scope.service(TrainingService).get_workout(workout_id)
    sets = workout.exercises[0].sets
    assert [(s.weight_kg, s.reps, s.done) for s in sets] == [(55, 10, True)] * 3 + [(60, 8, True)]

    assert more.undo is not None
    await call(seeded, more.undo.name, **more.undo.arguments)
    assert result.undo is not None
    undone = await call(seeded, result.undo.name, **result.undo.arguments)
    assert undone.summary == "3 sets deleted"
    async with seeded.scope() as scope:
        with pytest.raises(NotFoundError):
            await scope.service(TrainingService).get_workout(workout_id)


async def test_log_set_with_unknown_exercise_changes_nothing(seeded: Runtime) -> None:
    result = await call(seeded, "training_log_set", exercise="Quantenkniebeuge", reps=5)
    assert result.undo is None
    assert result.data["unresolved"] == ["Quantenkniebeuge"]
    assert result.summary == 'Exercise "Quantenkniebeuge" not found - nothing logged'


@pytest.mark.usefixtures("german")
async def test_log_set_answers_in_german(seeded: Runtime) -> None:
    await finish_open_workouts(seeded)
    result = await call(seeded, "training_log_set", exercise="Lat Pulldown", sets=2, reps=10, weight_kg=52.5)
    assert result.summary == "Latziehen: 2×10 @ 52,5 kg eingetragen (neues Workout)"
    assert result.data["exercise"] == "Latziehen"
    assert result.undo is not None
    undone = await call(seeded, result.undo.name, **result.undo.arguments)
    assert undone.summary == "2 Sätze gelöscht"
    missing = await call(seeded, "training_log_set", exercise="Quantenkniebeuge", reps=5)
    assert missing.summary == "Übung „Quantenkniebeuge“ nicht gefunden – nichts eingetragen"
