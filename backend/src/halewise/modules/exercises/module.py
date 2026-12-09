# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``exercises``."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog

from halewise.core.registry import ModuleSpec, ProcessKind
from halewise.core.runtime import Runtime
from halewise.modules.exercises.api import router
from halewise.modules.exercises.models import ExercisesExercise
from halewise.modules.exercises.ports import ExerciseService
from halewise.modules.exercises.seed import seed_exercises
from halewise.modules.exercises.service import ExerciseServiceImpl
from halewise.modules.exercises.tools import TOOLS

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(runtime: Runtime, process: ProcessKind) -> AsyncIterator[None]:
    """Load the built-in exercise library when the app starts (idempotent upsert by slug)."""
    if process == "app":
        async with runtime.scope() as scope:
            count = await seed_exercises(scope.session)
        log.info("exercises_seeded", count=count)
    yield


MODULE = ModuleSpec(
    name="exercises",
    layer=2,
    router=router,
    models=(ExercisesExercise,),
    services={ExerciseService: ExerciseServiceImpl},
    tools=TOOLS,
    lifespan=lifespan,
)
