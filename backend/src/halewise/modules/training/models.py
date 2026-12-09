# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``training`` module (prefixed ``training_``; no foreign keys to other modules).

Exercises are referenced by their plain ID (``exercises`` module). Workouts keep their sets when a routine, a plan or
an exercise is deleted: the history is never rewritten.
"""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, CreatedAt, UUIDPk, UUIDRef


class TrainingPlan(Base):
    """A training plan, e.g. "4er-Split"; exactly one is active."""

    __tablename__ = "training_plans"

    id: Mapped[UUIDPk]
    name: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[CreatedAt]


class TrainingRoutine(Base):
    """A routine of a plan, e.g. "Upper body A"."""

    __tablename__ = "training_routines"

    id: Mapped[UUIDPk]
    plan_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("training_plans.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[CreatedAt]


class TrainingRoutineExercise(Base):
    """An exercise of a routine with its targets."""

    __tablename__ = "training_routine_exercises"

    id: Mapped[UUIDPk]
    routine_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("training_routines.id", ondelete="CASCADE"), index=True
    )
    exercise_id: Mapped[UUIDRef]
    position: Mapped[int] = mapped_column(Integer)
    target_sets: Mapped[int] = mapped_column(Integer)
    rep_min: Mapped[int] = mapped_column(Integer)
    rep_max: Mapped[int] = mapped_column(Integer)
    rir: Mapped[int | None] = mapped_column(Integer)
    rest_s: Mapped[int | None] = mapped_column(Integer)
    superset: Mapped[int | None] = mapped_column(Integer)
    weight_step_kg: Mapped[float] = mapped_column(Float, default=2.5, server_default="2.5")
    created_at: Mapped[CreatedAt]


class TrainingWorkout(Base):
    """A training session; ``finished_at`` is set when the user finishes it."""

    __tablename__ = "training_workouts"

    id: Mapped[UUIDPk]
    routine_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("training_routines.id", ondelete="SET NULL"), index=True
    )
    plan_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), index=True)
    """Plan of the routine at the start (plain ID: stays in the history when the plan is deleted)."""
    name: Mapped[str] = mapped_column(String(100))
    """Routine name at the start (kept when the routine is renamed or deleted)."""
    day: Mapped[date] = mapped_column(Date, index=True)
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    note: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[CreatedAt]


class TrainingSet(Base):
    """One set of a workout; ``position`` orders the exercises, ``set_index`` the sets of one exercise."""

    __tablename__ = "training_sets"

    id: Mapped[UUIDPk]
    workout_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("training_workouts.id", ondelete="CASCADE"), index=True
    )
    exercise_id: Mapped[UUIDRef]
    position: Mapped[int] = mapped_column(Integer)
    set_index: Mapped[int] = mapped_column(Integer)
    weight_kg: Mapped[float] = mapped_column(Float, default=0.0)
    reps: Mapped[int] = mapped_column(Integer, default=0)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    warmup: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[CreatedAt]
