# SPDX-License-Identifier: AGPL-3.0-only

"""Fixtures of the training tests: a runtime with the exercise library loaded."""

from collections.abc import Awaitable, Callable

import pytest

from halewise.core.runtime import Runtime
from halewise.modules.exercises.ports import Exercise, ExerciseService
from halewise.modules.exercises.seed import seed_exercises

type FindExercise = Callable[[str], Awaitable[Exercise]]


@pytest.fixture
async def seeded(runtime: Runtime) -> Runtime:
    """The test runtime after loading the built-in exercises."""
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
    return runtime


@pytest.fixture
def find_exercise(seeded: Runtime) -> FindExercise:
    """Return a lookup of a built-in exercise by its exact English name (the default language)."""

    async def find(name: str) -> Exercise:
        async with seeded.scope() as scope:
            found = await scope.service(ExerciseService).list_exercises(name)
        return next(item for item in found if item.name == name)

    return find
