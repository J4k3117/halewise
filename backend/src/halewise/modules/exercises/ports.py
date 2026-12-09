# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``exercises`` module: the only file other modules may import.

Ports change additively only (update the fake and the contract tests in the same commit).
"""

from collections.abc import Mapping, Sequence
from typing import Final, Literal, Protocol

from pydantic import Field

from halewise.contracts.base import ContractModel
from halewise.core.i18n import Language

type MuscleGroup = Literal[
    "chest",
    "back",
    "upper_back",
    "lower_back",
    "shoulders",
    "side_delts",
    "rear_delts",
    "biceps",
    "triceps",
    "forearms",
    "quads",
    "hamstrings",
    "glutes",
    "adductors",
    "calves",
    "abs",
]
"""Fixed vocabulary of muscle groups (ids are stable; ``back`` = lats, ``shoulders`` = front delts)."""

MUSCLE_GROUP_LABELS: Final[Mapping[MuscleGroup, str]] = {
    "chest": "Brust",
    "back": "Lat",
    "upper_back": "Oberer Rücken",
    "lower_back": "Unterer Rücken",
    "shoulders": "Vordere Schulter",
    "side_delts": "Seitliche Schulter",
    "rear_delts": "Hintere Schulter",
    "biceps": "Bizeps",
    "triceps": "Trizeps",
    "forearms": "Unterarme",
    "quads": "Quadrizeps",
    "hamstrings": "Beinbizeps",
    "glutes": "Gesäß",
    "adductors": "Adduktoren",
    "calves": "Waden",
    "abs": "Bauch",
}
"""German label of every muscle group, in display order (grouped by body region)."""

MUSCLE_GROUP_LABELS_EN: Final[Mapping[MuscleGroup, str]] = {
    "chest": "Chest",
    "back": "Lats",
    "upper_back": "Upper back",
    "lower_back": "Lower back",
    "shoulders": "Front delts",
    "side_delts": "Side delts",
    "rear_delts": "Rear delts",
    "biceps": "Biceps",
    "triceps": "Triceps",
    "forearms": "Forearms",
    "quads": "Quads",
    "hamstrings": "Hamstrings",
    "glutes": "Glutes",
    "adductors": "Adductors",
    "calves": "Calves",
    "abs": "Abs",
}
"""English label of every muscle group, in display order."""

MUSCLE_GROUPS: Final[tuple[MuscleGroup, ...]] = tuple(MUSCLE_GROUP_LABELS)
"""All muscle groups in display order."""

type BodyRegion = Literal["chest", "back", "shoulders", "arms", "legs", "core"]
"""Body region that groups muscle groups for overviews (e.g. "Beine" = quads, hamstrings, glutes, ...)."""

BODY_REGION_LABELS: Final[Mapping[BodyRegion, str]] = {
    "chest": "Brust",
    "back": "Rücken",
    "shoulders": "Schultern",
    "arms": "Arme",
    "legs": "Beine",
    "core": "Bauch",
}
"""German label of every body region, in display order."""

BODY_REGION_LABELS_EN: Final[Mapping[BodyRegion, str]] = {
    "chest": "Chest",
    "back": "Back",
    "shoulders": "Shoulders",
    "arms": "Arms",
    "legs": "Legs",
    "core": "Core",
}
"""English label of every body region, in display order."""

MUSCLE_GROUP_REGION: Final[Mapping[MuscleGroup, BodyRegion]] = {
    "chest": "chest",
    "back": "back",
    "upper_back": "back",
    "lower_back": "back",
    "shoulders": "shoulders",
    "side_delts": "shoulders",
    "rear_delts": "shoulders",
    "biceps": "arms",
    "triceps": "arms",
    "forearms": "arms",
    "quads": "legs",
    "hamstrings": "legs",
    "glutes": "legs",
    "adductors": "legs",
    "calves": "legs",
    "abs": "core",
}
"""Body region of every muscle group."""

DEFAULT_VOLUME_LIMITS: Final = (10, 20)
"""Optimal working sets per muscle group and week (min, max) unless :data:`VOLUME_LIMITS` says otherwise."""

_SMALL_GROUP_LIMITS: Final[dict[MuscleGroup, tuple[int, int]]] = {
    "shoulders": (4, 12),  # front delts: pressing counts half and covers most of it
    "lower_back": (3, 10),
    "forearms": (4, 12),
    "adductors": (4, 12),
}

VOLUME_LIMITS: Final[Mapping[MuscleGroup, tuple[int, int]]] = {
    group: _SMALL_GROUP_LIMITS.get(group, DEFAULT_VOLUME_LIMITS) for group in MUSCLE_GROUPS
}
"""Optimal working sets per muscle group and week (min, max): "optimal" only once the minimum is reached.

The targets apply per muscle group; a body region (e.g. legs) has no target of its own because it mixes large and
small muscles.
"""

SECONDARY_GROUP_WEIGHT: Final = 0.5
"""A set counts this much for each secondary muscle group of the exercise (volume analysis)."""

type Equipment = Literal[
    "barbell",
    "dumbbell",
    "ez_bar",
    "machine",
    "smith_machine",
    "cable",
    "bodyweight",
    "kettlebell",
    "band",
    "other",
]
"""What the exercise is done with."""

EQUIPMENT_LABELS: Final[Mapping[Equipment, str]] = {
    "barbell": "Langhantel",
    "dumbbell": "Kurzhantel",
    "ez_bar": "SZ-Stange",
    "machine": "Maschine",
    "smith_machine": "Multipresse",
    "cable": "Kabelzug",
    "bodyweight": "Körpergewicht",
    "kettlebell": "Kettlebell",
    "band": "Band",
    "other": "Sonstiges",
}
"""German label of every equipment kind."""

EQUIPMENT_LABELS_EN: Final[Mapping[Equipment, str]] = {
    "barbell": "Barbell",
    "dumbbell": "Dumbbell",
    "ez_bar": "EZ bar",
    "machine": "Machine",
    "smith_machine": "Smith machine",
    "cable": "Cable",
    "bodyweight": "Bodyweight",
    "kettlebell": "Kettlebell",
    "band": "Band",
    "other": "Other",
}
"""English label of every equipment kind."""


def muscle_group_label(group: MuscleGroup, language: Language) -> str:
    """Return the label of a muscle group in ``language``."""
    return (MUSCLE_GROUP_LABELS if language == "de" else MUSCLE_GROUP_LABELS_EN)[group]


def body_region_label(region: BodyRegion, language: Language) -> str:
    """Return the label of a body region in ``language``."""
    return (BODY_REGION_LABELS if language == "de" else BODY_REGION_LABELS_EN)[region]


def equipment_label(equipment: Equipment, language: Language) -> str:
    """Return the label of an equipment kind in ``language``."""
    return (EQUIPMENT_LABELS if language == "de" else EQUIPMENT_LABELS_EN)[equipment]


type ExerciseKind = Literal["weight_reps", "reps", "time", "distance"]
"""How a set is measured: weight × reps, reps only, a duration or a distance."""


def counts_as_working_set(weight_kg: float, reps: int, warmup: bool, equipment: Equipment) -> bool:
    """Whether a logged set counts as a working set for "sets per muscle group".

    Warm-ups and sets without repetitions never count. A set at 0 kg counts only for bodyweight exercises: at a
    machine, cable or with a barbell nothing was moved (e.g. a workout finished without entering weights).
    """
    if warmup or reps <= 0:
        return False
    return weight_kg > 0 or equipment == "bodyweight"


class MuscleGroupInfo(ContractModel):
    """A muscle group with its label (in the user's language) and body region."""

    id: MuscleGroup
    label: str
    region: BodyRegion | None = None
    region_label: str | None = None


class Exercise(ContractModel):
    """An exercise of the library (built-in) or created by the user (custom)."""

    id: str
    slug: str | None = None
    """Stable key of a built-in exercise (``None`` for custom exercises)."""
    name: str
    """Name in the user's language for built-in exercises (``"Lat Pulldown"`` / ``"Latziehen"``); custom
    exercises keep the name the user gave them."""
    primary_group: MuscleGroup
    secondary_groups: list[MuscleGroup] = Field(default_factory=list)
    """Muscle groups that also work; they count half (:data:`SECONDARY_GROUP_WEIGHT`) in volume analyses."""
    equipment: Equipment
    kind: ExerciseKind
    custom: bool
    """Created by the user (only custom exercises can be renamed or deleted)."""


class ExerciseIn(ContractModel):
    """A new custom exercise."""

    name: str = Field(min_length=1, max_length=100)
    primary_group: MuscleGroup
    secondary_groups: list[MuscleGroup] = Field(default_factory=list, max_length=10)
    equipment: Equipment = "other"
    kind: ExerciseKind = "weight_reps"


class ExerciseUpdate(ContractModel):
    """Changes to a custom exercise (omitted fields stay as they are)."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    primary_group: MuscleGroup | None = None
    secondary_groups: list[MuscleGroup] | None = Field(default=None, max_length=10)
    equipment: Equipment | None = None
    kind: ExerciseKind | None = None


class ExerciseService(Protocol):
    """Look up exercises and muscle groups; manage custom exercises."""

    async def list_exercises(
        self, query: str | None = None, group: MuscleGroup | None = None, limit: int | None = None
    ) -> list[Exercise]:
        """Return exercises matching ``query`` (all words, case- and umlaut-insensitive) and ``group``.

        Built-in exercises match by their English and their German name. Without a query the result is sorted by
        the displayed name; with a query the best matches come first.
        """
        ...

    async def search(self, query: str, limit: int = 10) -> list[Exercise]:
        """Return the best matches for ``query``, best first; tolerates typos (for names typed in a chat)."""
        ...

    async def by_group(self, group: MuscleGroup) -> list[Exercise]:
        """Return the exercises whose primary muscle group is ``group``, sorted by name."""
        ...

    async def by_ids(self, exercise_ids: Sequence[str]) -> list[Exercise]:
        """Return the existing exercises of ``exercise_ids`` (unknown IDs are skipped), in the given order."""
        ...

    async def get(self, exercise_id: str) -> Exercise:
        """Return one exercise.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def create(self, data: ExerciseIn) -> Exercise:
        """Create a custom exercise.

        Raises:
            ConflictError: If an exercise with the same name exists.
        """
        ...

    async def update(self, exercise_id: str, data: ExerciseUpdate) -> Exercise:
        """Rename or re-categorize a custom exercise.

        Raises:
            NotFoundError: If it does not exist.
            ValidationFailedError: If it is a built-in exercise.
            ConflictError: If the new name is taken.
        """
        ...

    async def delete(self, exercise_id: str) -> None:
        """Delete a custom exercise and publish ``exercises.exercise_deleted``.

        Raises:
            NotFoundError: If it does not exist.
            ValidationFailedError: If it is a built-in exercise.
        """
        ...
