# SPDX-License-Identifier: AGPL-3.0-only

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from halewise.modules.body.csv_import import CsvImportError, parse_weight_csv
from halewise.modules.body.ports import TrendPoint
from halewise.modules.body.trend import weekly_rate

BERLIN = ZoneInfo("Europe/Berlin")

SAMSUNG = """com.samsung.health.weight,6313008,3
com.samsung.health.weight.start_time,com.samsung.health.weight.weight,com.samsung.health.weight.body_fat,com.samsung.health.weight.time_offset,com.samsung.health.weight.deviceuuid
2026-10-30 05:22:00.000,84.2,19.0,UTC+0100,abc
2026-10-31 07:41:00.000,85.1,,UTC+0100,abc
2026-10-31 07:45:00.000,,,UTC+0100,abc
"""

OPENSCALE = """"dateTime","weight","fat","water","muscle","comment"
"2026-10-30 06:22","84.2","19.0","55.0","77.0",""
"2026-10-22 10:11","7.2","","","",""
"""

TABLE = """Datum;Gewicht
31.10.2026;85,1
30.10.2026;84,2
kaputt;80
"""


def test_samsung_health_export_uses_utc_and_offset() -> None:
    parsed = parse_weight_csv(SAMSUNG, BERLIN)
    assert parsed.format == "samsung_health"
    assert [item.weight_kg for item in parsed.weights] == [84.2, 85.1]
    first = parsed.weights[0].measured_at
    assert first.astimezone(UTC) == datetime(2026, 10, 30, 5, 22, tzinfo=UTC)
    assert first.utcoffset() == timedelta(hours=1)
    assert parsed.invalid == 1


def test_openscale_export_uses_local_time_and_drops_implausible_weights() -> None:
    parsed = parse_weight_csv(OPENSCALE, BERLIN)
    assert parsed.format == "openscale"
    assert [(item.measured_at, item.weight_kg) for item in parsed.weights] == [
        (datetime(2026, 10, 30, 6, 22, tzinfo=BERLIN), 84.2)
    ]
    assert parsed.invalid == 1  # 7.2 kg (a cat on the scale)


def test_simple_table_with_semicolons_and_decimal_commas() -> None:
    parsed = parse_weight_csv("\ufeff" + TABLE, UTC)
    assert parsed.format == "table"
    assert [(item.measured_at.date(), item.weight_kg) for item in parsed.weights] == [
        (date(2026, 10, 31), 85.1),
        (date(2026, 10, 30), 84.2),
    ]
    assert parsed.invalid == 1


def test_file_without_weight_column_is_rejected() -> None:
    with pytest.raises(CsvImportError, match="No columns for date and weight found") as error:
        parse_weight_csv("Datum,Schritte\n2026-10-30,9000\n", BERLIN)
    assert error.value.text.de == "Keine Spalten für Datum und Gewicht gefunden."


def point(day: int, trend: float) -> TrendPoint:
    return TrendPoint(day=date(2026, 10, day), scale_kg=trend, trend_kg=trend)


def test_weekly_rate_from_the_trend_window() -> None:
    assert weekly_rate([]) is None
    assert weekly_rate([point(1, 86), point(5, 85.8)]) is None  # fewer than 7 days
    # 14-day window: 1 Oct is outside, 3 Oct (86.0) to 17 Oct (85.3) = -0.7 kg in 14 days
    points = [point(1, 90), point(3, 86.0), point(10, 85.6), point(17, 85.3)]
    assert weekly_rate(points) == -0.35
