# SPDX-License-Identifier: AGPL-3.0-only

"""Several weights at once (connected scales): duplicates are skipped like in the CSV import."""

import random
from datetime import UTC, datetime, timedelta

from halewise.core.runtime import Scope
from halewise.modules.body.ports import BodyService, WeightIn


async def test_add_weights_skips_duplicates_by_minute_and_by_day(db_scope: Scope) -> None:
    service = db_scope.service(BodyService)
    start = datetime(2070, 1, 1, 6, 0, tzinfo=UTC) + timedelta(days=random.randrange(3650))
    await service.add_weight(WeightIn(weight_kg=80.0, measured_at=start, source="import"))

    batch = await service.add_weights(
        [
            # same minute as the stored weight
            WeightIn(weight_kg=80.4, measured_at=start + timedelta(seconds=20), source="withings"),
            # same day, weight within 0.05 kg
            WeightIn(weight_kg=80.03, measured_at=start + timedelta(hours=3), source="withings"),
            WeightIn(weight_kg=79.6, measured_at=start + timedelta(days=1), source="withings"),
            WeightIn(weight_kg=79.4, measured_at=start + timedelta(days=2), source="withings"),
        ]
    )

    assert (batch.imported, batch.duplicates) == (2, 2)
    assert batch.first_day is not None
    assert batch.last_day is not None
    assert (batch.last_day - batch.first_day).days == 1
    stored = await service.list_weights(start=start.date(), end=(start + timedelta(days=2)).date())
    assert [(item.weight_kg, item.source) for item in stored] == [
        (80.0, "import"),
        (79.6, "withings"),
        (79.4, "withings"),
    ]


async def test_body_fat_is_stored_and_smoothed_in_the_trend(db_scope: Scope) -> None:
    service = db_scope.service(BodyService)
    start = datetime(2080, 1, 1, 6, 0, tzinfo=UTC) + timedelta(days=random.randrange(3650))
    batch = await service.add_weights(
        [
            WeightIn(weight_kg=80.0, measured_at=start, body_fat_pct=22.04, source="withings"),
            WeightIn(weight_kg=79.8, measured_at=start + timedelta(days=1), source="withings"),
            WeightIn(
                weight_kg=79.7, measured_at=start + timedelta(days=2), body_fat_pct=20.0, source="withings"
            ),
        ]
    )
    assert batch.imported == 3
    manual = await service.add_weight(
        WeightIn(weight_kg=79.5, measured_at=start + timedelta(days=3), body_fat_pct=21.0)
    )
    assert manual.body_fat_pct == 21.0

    end = (start + timedelta(days=3)).date()
    stored = await service.list_weights(start=start.date(), end=end)
    assert [item.body_fat_pct for item in stored] == [22.0, None, 20.0, 21.0]

    points = await service.trend(start.date(), end)
    assert [point.body_fat_pct for point in points] == [22.0, None, 20.0, 21.0]
    assert points[0].body_fat_trend_pct == 22.0
    assert points[1].body_fat_trend_pct is None
    smoothed = points[2].body_fat_trend_pct
    assert smoothed is not None
    assert 20.0 < smoothed < 22.0
