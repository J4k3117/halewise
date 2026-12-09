# SPDX-License-Identifier: AGPL-3.0-only

"""Time source. Domain code gets the time from an injected :class:`Clock`, never from ``datetime.now()``."""

from datetime import UTC, date, datetime, time, timedelta, tzinfo
from pathlib import Path
from typing import Final, Protocol


class Clock(Protocol):
    """Port: source of the current time (sync)."""

    def now(self) -> datetime:
        """Return the current time as a timezone-aware UTC datetime."""
        ...


class SystemClock:
    """Clock backed by the system time."""

    def now(self) -> datetime:
        """Return the current UTC time."""
        return datetime.now(UTC)


MAX_OFFSET: Final = timedelta(days=3650)
"""Largest offset a :class:`ShiftableClock` accepts."""


class ShiftableClock:
    """System clock plus an offset that every process of an installation shares (time travel in demos and tests).

    The offset lives in a small file (``<data_dir>/clock-offset``), so the app and the worker move together. Only
    the ``demo`` and ``cloud`` profiles use this clock (``PUT /api/system/clock``); the offset never goes back
    before the real time.

    Args:
        offset_file: File that stores the offset in seconds.
        base: Underlying time source (default: the system clock).
    """

    def __init__(self, offset_file: Path, *, base: Clock | None = None) -> None:
        self._file = offset_file
        self._base: Clock = base if base is not None else SystemClock()
        self._stamp: tuple[int, int] | None = None
        self._offset = timedelta(0)

    @property
    def offset(self) -> timedelta:
        """Current offset (re-read whenever another process changed the file)."""
        try:
            stat = self._file.stat()
        except OSError:
            self._stamp, self._offset = None, timedelta(0)
            return self._offset
        stamp = (stat.st_mtime_ns, stat.st_size)
        if stamp != self._stamp:
            try:
                seconds = float(self._file.read_text(encoding="utf-8").strip() or 0)
            except (OSError, ValueError):
                seconds = 0.0
            self._stamp, self._offset = stamp, _clamp(timedelta(seconds=seconds))
        return self._offset

    def now(self) -> datetime:
        """Return the system time plus the offset."""
        return self._base.now() + self.offset

    def set_offset(self, offset: timedelta) -> None:
        """Store a new offset for every process (atomic write).

        Raises:
            ValueError: If the offset is negative or larger than :data:`MAX_OFFSET`.
        """
        if offset < timedelta(0) or offset > MAX_OFFSET:
            raise ValueError(f"clock offset must be between 0 and {MAX_OFFSET.days} days")
        self._file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._file.with_name(f"{self._file.name}.tmp")
        temporary.write_text(f"{offset.total_seconds()}\n", encoding="utf-8")
        temporary.replace(self._file)
        self._stamp = None


def _clamp(offset: timedelta) -> timedelta:
    return min(max(offset, timedelta(0)), MAX_OFFSET)


class FrozenClock:
    """Clock for tests and replays: time only moves when told to.

    Args:
        at: Initial time; must be timezone-aware.
    """

    def __init__(self, at: datetime) -> None:
        self._now = _require_aware(at)

    def now(self) -> datetime:
        """Return the frozen time."""
        return self._now

    def set(self, at: datetime) -> None:
        """Jump to ``at`` (timezone-aware)."""
        self._now = _require_aware(at)

    def advance(self, delta: timedelta | None = None, /, **kwargs: float) -> datetime:
        """Move the clock forward and return the new time.

        Args:
            delta: Amount of time to add.
            **kwargs: Alternatively ``timedelta`` keyword arguments, e.g. ``days=1``.

        Returns:
            The new current time.
        """
        step = delta if delta is not None else timedelta(**kwargs)
        self._now += step
        return self._now


def _require_aware(at: datetime) -> datetime:
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("FrozenClock needs a timezone-aware datetime")
    return at.astimezone(UTC)


def local_date(at: datetime, zone: tzinfo) -> date:
    """Return the calendar day of ``at`` in ``zone`` (the user's day, not the UTC day)."""
    return at.astimezone(zone).date()


def day_start(day: date, zone: tzinfo) -> datetime:
    """Return the first moment of ``day`` in ``zone``, as UTC."""
    return datetime.combine(day, time.min, tzinfo=zone).astimezone(UTC)
