# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``training``."""

from halewise.contracts.events import ExerciseDeleted
from halewise.core.events import Subscription
from halewise.core.registry import ModuleSpec
from halewise.core.runtime import Scope
from halewise.modules.training.api import router
from halewise.modules.training.models import (
    TrainingPlan,
    TrainingRoutine,
    TrainingRoutineExercise,
    TrainingSet,
    TrainingWorkout,
)
from halewise.modules.training.ports import TrainingService
from halewise.modules.training.service import TrainingServiceImpl
from halewise.modules.training.tools import TOOLS


async def on_exercise_deleted(event: ExerciseDeleted, scope: Scope) -> None:
    """Drop a deleted exercise from all routines; logged workout sets stay in the history."""
    await TrainingServiceImpl(scope).remove_exercise_from_routines(event.exercise_id)


MODULE = ModuleSpec(
    name="training",
    layer=3,
    router=router,
    models=(TrainingPlan, TrainingRoutine, TrainingRoutineExercise, TrainingWorkout, TrainingSet),
    subscriptions=(
        Subscription(event=ExerciseDeleted, handler=on_exercise_deleted, name="training.exercise_deleted"),
    ),
    services={TrainingService: TrainingServiceImpl},
    tools=TOOLS,
)
