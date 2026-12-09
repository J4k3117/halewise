# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.exercises.ports.ExerciseService`.

The library is small (about 170 built-in plus a few custom exercises), so searching loads the candidate rows and
ranks them in Python (:mod:`halewise.modules.exercises.search`): that keeps umlaut folding, word order and typo
tolerance in one tested place.

Built-in exercises have a German name (stored) and an English name (:data:`~halewise.modules.exercises.seed.
ENGLISH_NAMES`): the service shows the one of the user's language and matches searches against both.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import select

from halewise.contracts.events import ExerciseDeleted
from halewise.core.errors import ConflictError, NotFoundError, ValidationFailedError
from halewise.core.i18n import Language, Text
from halewise.core.runtime import Scope
from halewise.modules.exercises.models import ExercisesExercise
from halewise.modules.exercises.ports import Exercise, ExerciseIn, ExerciseUpdate, MuscleGroup
from halewise.modules.exercises.search import match_rank, normalize
from halewise.modules.exercises.seed import ENGLISH_NAMES

_NOT_FOUND = Text("This exercise does not exist.", "Diese Übung gibt es nicht.")


def display_name(row: ExercisesExercise, language: Language) -> str:
    """Return the name of an exercise in ``language`` (custom exercises keep the user's name)."""
    if language == "en" and row.slug is not None and not row.custom:
        return ENGLISH_NAMES.get(row.slug, row.name)
    return row.name


def _names(row: ExercisesExercise) -> list[str]:
    """Every name ``row`` is found by: the stored name plus the English one of a built-in exercise."""
    english = ENGLISH_NAMES.get(row.slug) if row.slug is not None and not row.custom else None
    return [row.name] if english is None or english == row.name else [row.name, english]


def _rank(query: str, row: ExercisesExercise, *, fuzzy: bool = False) -> tuple[int, float] | None:
    """Best :func:`match_rank` over every name of ``row``."""
    ranks = [rank for name in _names(row) if (rank := match_rank(query, name, fuzzy=fuzzy)) is not None]
    return min(ranks, default=None)


def _to_dto(row: ExercisesExercise, language: Language) -> Exercise:
    return Exercise(
        id=row.id,
        slug=row.slug,
        name=display_name(row, language),
        primary_group=row.primary_group,  # pyright: ignore[reportArgumentType] - stored values are MuscleGroup literals
        secondary_groups=list(row.secondary_groups),  # pyright: ignore[reportArgumentType]
        equipment=row.equipment,  # pyright: ignore[reportArgumentType]
        kind=row.kind,  # pyright: ignore[reportArgumentType]
        custom=row.custom,
    )


def _sort_key(row: ExercisesExercise, language: Language) -> str:
    return normalize(display_name(row, language))


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def _unique_groups(primary: str, secondary: Sequence[str]) -> list[str]:
    return [group for group in dict.fromkeys(secondary) if group != primary]


class ExerciseServiceImpl:
    """Exercises backed by the ``exercises_exercises`` table."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    async def _rows(self, language: Language, group: MuscleGroup | None = None) -> list[ExercisesExercise]:
        query = select(ExercisesExercise)
        if group is not None:
            query = query.where(ExercisesExercise.primary_group == group)
        rows = list((await self._scope.session.scalars(query)).all())
        rows.sort(key=lambda row: _sort_key(row, language))
        return rows

    async def _row(self, exercise_id: str) -> ExercisesExercise:
        row = await self._scope.session.get(ExercisesExercise, exercise_id)
        if row is None:
            raise NotFoundError(_NOT_FOUND)
        return row

    async def _ensure_name_free(self, name: str, *, except_id: str | None = None) -> None:
        language = await self._scope.language()
        wanted = normalize(name)
        for row in await self._rows(language):
            if row.id != except_id and any(normalize(item) == wanted for item in _names(row)):
                shown = display_name(row, language)
                raise ConflictError(
                    Text(f'The exercise "{shown}" already exists.', f"Die Übung „{shown}“ gibt es schon.")
                )

    async def list_exercises(
        self, query: str | None = None, group: MuscleGroup | None = None, limit: int | None = None
    ) -> list[Exercise]:
        """Return exercises matching ``query`` and ``group``; best matches first when searching."""
        language = await self._scope.language()
        rows = await self._rows(language, group)
        if query is not None and query.strip():
            ranked = [(rank, row) for row in rows if (rank := _rank(query, row)) is not None]
            ranked.sort(key=lambda item: (item[0], _sort_key(item[1], language)))
            rows = [row for _, row in ranked]
        if limit is not None:
            rows = rows[:limit]
        return [_to_dto(row, language) for row in rows]

    async def search(self, query: str, limit: int = 10) -> list[Exercise]:
        """Return the best matches for ``query`` (typos tolerated), best first."""
        language = await self._scope.language()
        ranked = [
            (rank, row)
            for row in await self._rows(language)
            if (rank := _rank(query, row, fuzzy=True)) is not None
        ]
        ranked.sort(key=lambda item: (item[0], _sort_key(item[1], language)))
        return [_to_dto(row, language) for _, row in ranked[:limit]]

    async def by_group(self, group: MuscleGroup) -> list[Exercise]:
        """Return the exercises of a primary muscle group, sorted by the displayed name."""
        language = await self._scope.language()
        return [_to_dto(row, language) for row in await self._rows(language, group)]

    async def by_ids(self, exercise_ids: Sequence[str]) -> list[Exercise]:
        """Return the existing exercises of ``exercise_ids`` in the given order."""
        wanted = [exercise_id for exercise_id in dict.fromkeys(exercise_ids) if _is_uuid(exercise_id)]
        if not wanted:
            return []
        rows = (
            await self._scope.session.scalars(
                select(ExercisesExercise).where(ExercisesExercise.id.in_(wanted))
            )
        ).all()
        by_id = {row.id: row for row in rows}
        language = await self._scope.language()
        return [_to_dto(by_id[exercise_id], language) for exercise_id in wanted if exercise_id in by_id]

    async def get(self, exercise_id: str) -> Exercise:
        """Return one exercise."""
        return _to_dto(await self._row(exercise_id), await self._scope.language())

    async def create(self, data: ExerciseIn) -> Exercise:
        """Create a custom exercise."""
        name = " ".join(data.name.split())
        await self._ensure_name_free(name)
        row = ExercisesExercise(
            name=name,
            primary_group=data.primary_group,
            secondary_groups=_unique_groups(data.primary_group, data.secondary_groups),
            equipment=data.equipment,
            kind=data.kind,
            custom=True,
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        return _to_dto(row, await self._scope.language())

    async def update(self, exercise_id: str, data: ExerciseUpdate) -> Exercise:
        """Rename or re-categorize a custom exercise."""
        row = await self._row(exercise_id)
        if not row.custom:
            raise ValidationFailedError(
                Text(
                    "Built-in exercises cannot be changed.",
                    "Mitgelieferte Übungen können nicht geändert werden.",
                )
            )
        if data.name is not None:
            name = " ".join(data.name.split())
            await self._ensure_name_free(name, except_id=row.id)
            row.name = name
        if data.primary_group is not None:
            row.primary_group = data.primary_group
        if data.secondary_groups is not None:
            row.secondary_groups = list(data.secondary_groups)
        row.secondary_groups = _unique_groups(row.primary_group, row.secondary_groups)
        if data.equipment is not None:
            row.equipment = data.equipment
        if data.kind is not None:
            row.kind = data.kind
        await self._scope.session.flush()
        return _to_dto(row, await self._scope.language())

    async def delete(self, exercise_id: str) -> None:
        """Delete a custom exercise and publish ``exercises.exercise_deleted``."""
        row = await self._row(exercise_id)
        if not row.custom:
            raise ValidationFailedError(
                Text(
                    "Built-in exercises cannot be deleted.",
                    "Mitgelieferte Übungen können nicht gelöscht werden.",
                )
            )
        await self._scope.session.delete(row)
        await self._scope.session.flush()
        await self._scope.bus.publish(ExerciseDeleted(exercise_id=exercise_id))
