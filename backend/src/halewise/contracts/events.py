# SPDX-License-Identifier: AGPL-3.0-only

"""Domain events exchanged between modules.

Events are the only way for a lower layer to inform a higher one ("upward communication = events"). They are
published through :class:`halewise.core.events.EventBus` and delivered after the publishing transaction
committed. The UI receives them via ``/api/events`` (SSE) to refresh its caches.

Every event class declares a literal ``type`` (``"<module>.<name>"``). New events are added here by the
maintainers (contract change); payloads only grow additively.
"""

from datetime import date
from typing import Literal

from pydantic import Field

from halewise.contracts.base import ContractModel


class DomainEvent(ContractModel):
    """Base class of all domain events (subclasses declare ``type: Literal["<module>.<name>"]``)."""

    @classmethod
    def event_type(cls) -> str:
        """Return the wire name of this event class.

        Raises:
            TypeError: If the class does not declare a literal ``type`` with a default.
        """
        field = cls.model_fields.get("type")
        if field is None or not isinstance(field.default, str):
            raise TypeError(f"{cls.__name__} must declare `type: Literal[...]` with a default")
        return field.default


class ExerciseDeleted(DomainEvent):
    """A custom exercise was deleted. Subscribers: training (keep history, drop from routines)."""

    type: Literal["exercises.exercise_deleted"] = "exercises.exercise_deleted"
    exercise_id: str


class WorkoutFinished(DomainEvent):
    """A workout session was finished (also automatically on a later day). Subscribers: none yet (UI refresh)."""

    type: Literal["training.workout_finished"] = "training.workout_finished"
    workout_id: str
    day: date


class WorkoutUpdated(DomainEvent):
    """A finished workout was changed (sets, day, name or note). Subscribers: none yet (UI refresh)."""

    type: Literal["training.workout_updated"] = "training.workout_updated"
    workout_id: str
    day: date
    """Day after the change."""


class WorkoutDeleted(DomainEvent):
    """A workout was deleted with its sets. Subscribers: none yet (UI refresh)."""

    type: Literal["training.workout_deleted"] = "training.workout_deleted"
    workout_id: str
    day: date


class DiaryChanged(DomainEvent):
    """The food diary of a day changed. Subscribers: goals (adaptive budget), insights."""

    type: Literal["nutrition.diary_changed"] = "nutrition.diary_changed"
    day: date


class WeightLogged(DomainEvent):
    """A body weight measurement was stored (any source). Subscribers: goals, insights."""

    type: Literal["body.weight_logged"] = "body.weight_logged"
    measurement_id: str
    day: date


class CoachReviewCreated(DomainEvent):
    """The coach wrote a weekly review into a chat session. Subscribers: none yet (UI refresh: new message)."""

    type: Literal["coach.review_created"] = "coach.review_created"
    session_id: str
    """Chat session that holds the review."""
    week: str = Field(pattern=r"^\d{4}-W(0[1-9]|[1-4]\d|5[0-3])$")
    """Reviewed ISO calendar week, e.g. ``2026-W46``."""
