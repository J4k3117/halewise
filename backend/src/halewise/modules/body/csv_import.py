# SPDX-License-Identifier: AGPL-3.0-only

"""Reading scale weights from CSV exports (pure functions, no I/O).

Supported formats (detected by their header):

* **Samsung Health** (``com.samsung.health.weight.*.csv``): an optional first metadata line, columns
  ``start_time`` (UTC) and ``weight``, optionally ``time_offset`` like ``UTC+0100``; column names may carry the
  prefix ``com.samsung.health.weight.``.
* **openScale**: columns ``dateTime`` (local time, ``YYYY-MM-DD HH:MM``) and ``weight``.
* **Simple tables**: a date column (``date``, ``datum``, ``time``, ``zeit``) and a weight column
  (``weight``, ``gewicht``, ``kg``); comma or semicolon separated, decimal point or comma.
"""

import csv
import io
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from typing import Final, Literal

from halewise.core.i18n import Text

type CsvFormat = Literal["samsung_health", "openscale", "table"]
"""Detected export format."""

SAMSUNG_PREFIX: Final = "com.samsung.health.weight."
MIN_KG: Final = 20.0
MAX_KG: Final = 400.0
DATE_COLUMNS: Final = ("start_time", "datetime", "date", "datum", "time", "zeit", "timestamp")
WEIGHT_COLUMNS: Final = ("weight", "gewicht", "weight_kg", "kg")
_OFFSET = re.compile(r"^UTC([+-])(\d{2}):?(\d{2})$")
_FORMATS: Final = (
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%d.%m.%Y %H:%M:%S",
    "%d.%m.%Y %H:%M",
    "%Y-%m-%d",
    "%d.%m.%Y",
)


class CsvImportError(ValueError):
    """The file has no recognizable date and weight columns.

    Args:
        text: Message for the user in every language (``str()`` is the English one).
    """

    def __init__(self, text: Text) -> None:
        super().__init__(text.en)
        self.text = text


@dataclass(frozen=True, slots=True)
class ParsedWeight:
    """One measurement read from the file."""

    measured_at: datetime
    """Time-zone aware time of the measurement."""
    weight_kg: float


@dataclass(frozen=True, slots=True)
class ParsedCsv:
    """Result of reading a file: the measurements and the number of unusable data rows."""

    format: CsvFormat
    weights: list[ParsedWeight]
    invalid: int


def _clean(name: str) -> str:
    name = name.strip().strip('"').strip().lower()
    return name.removeprefix(SAMSUNG_PREFIX)


def _parse_number(text: str) -> float | None:
    text = text.strip().replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _parse_time(text: str, zone: tzinfo, offset: str | None, utc: bool) -> datetime | None:
    text = text.strip()
    if not text:
        return None
    try:  # ISO with offset, e.g. 2026-10-31T08:41:00+01:00
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is not None:
            return parsed
    except ValueError:
        parsed = None
    if parsed is None:
        for pattern in _FORMATS:
            try:
                parsed = datetime.strptime(text, pattern)  # noqa: DTZ007 - the zone is attached below
                break
            except ValueError:
                continue
    if parsed is None:
        return None
    if utc:
        moment = parsed.replace(tzinfo=UTC)
        match = _OFFSET.match(offset.strip()) if offset else None
        if match:
            sign = 1 if match.group(1) == "+" else -1
            shift = timedelta(hours=int(match.group(2)), minutes=int(match.group(3))) * sign
            return moment.astimezone(timezone(shift))
        return moment
    return parsed.replace(tzinfo=zone)


def _header(rows: list[list[str]]) -> tuple[int, list[str]]:
    """Find the header row: the first one (of the first three) with a date and a weight column."""
    for index, row in enumerate(rows[:3]):
        names = [_clean(cell) for cell in row]
        if any(name in WEIGHT_COLUMNS for name in names) and any(name in DATE_COLUMNS for name in names):
            return index, names
    raise CsvImportError(
        Text("No columns for date and weight found.", "Keine Spalten für Datum und Gewicht gefunden.")
    )


def parse_weight_csv(text: str, zone: tzinfo) -> ParsedCsv:
    """Read the measurements of a CSV export.

    Args:
        text: File content.
        zone: Time zone for times without zone (openScale, simple tables).

    Returns:
        The measurements (weights outside 20–400 kg and unreadable rows are counted as invalid).

    Raises:
        CsvImportError: If no date and weight columns can be found.
    """
    text = text.lstrip("﻿")
    sample = "\n".join(text.splitlines()[:5])
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    rows = [
        row for row in csv.reader(io.StringIO(text), delimiter=delimiter) if any(cell.strip() for cell in row)
    ]
    start, names = _header(rows)
    samsung = "start_time" in names or (start > 0 and SAMSUNG_PREFIX.rstrip(".") in ",".join(rows[0]).lower())
    kind: CsvFormat = "samsung_health" if samsung else "openscale" if "datetime" in names else "table"
    date_column = next(names.index(name) for name in DATE_COLUMNS if name in names)
    weight_column = next(names.index(name) for name in WEIGHT_COLUMNS if name in names)
    offset_column = names.index("time_offset") if "time_offset" in names else None

    weights: list[ParsedWeight] = []
    invalid = 0
    for row in rows[start + 1 :]:
        if len(row) <= max(date_column, weight_column):
            invalid += 1
            continue
        offset = row[offset_column] if offset_column is not None and offset_column < len(row) else None
        measured_at = _parse_time(row[date_column], zone, offset, utc=kind == "samsung_health")
        weight = _parse_number(row[weight_column])
        if measured_at is None or weight is None or not MIN_KG < weight < MAX_KG:
            invalid += 1
            continue
        weights.append(ParsedWeight(measured_at=measured_at, weight_kg=round(weight, 2)))
    return ParsedCsv(format=kind, weights=weights, invalid=invalid)
