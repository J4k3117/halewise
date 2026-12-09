# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``body`` module: the only file other modules may import.

Ports change additively only (update the tests in the same commit).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, Literal, Protocol

from pydantic import Field

from halewise.contracts.base import ContractModel
from halewise.core.media import MAX_MEDIA_BYTES

type WeightSource = Literal["manual", "chat", "health_connect", "import", "withings"]
"""Where a measurement came from."""


class WeightIn(ContractModel):
    """A new body weight measurement."""

    weight_kg: float = Field(gt=20, lt=400)
    """Scale weight in kilograms."""
    measured_at: datetime | None = None
    """Time of the measurement (default: now)."""
    source: WeightSource = "manual"
    note: str | None = Field(default=None, max_length=500)
    body_fat_pct: float | None = Field(default=None, gt=2, lt=75)
    """Body fat in percent as estimated by the scale (bioimpedance: unreliable, only the trend counts)."""


class WeightMeasurement(ContractModel):
    """A stored scale weight."""

    id: str
    weight_kg: float
    measured_at: datetime
    day: date
    """Calendar day of the measurement in the user's time zone."""
    source: WeightSource
    note: str | None = None
    body_fat_pct: float | None = None
    """Body fat in percent as estimated by the scale, if it measured one."""


class TrendPoint(ContractModel):
    """Smoothed weight of one day (only days with at least one measurement)."""

    day: date
    scale_kg: float
    """Mean of the scale weights of that day."""
    trend_kg: float
    """Smoothed trend weight (outliers damped)."""
    outlier: bool = False
    """Whether the day's scale weight was damped as an outlier."""
    body_fat_pct: float | None = None
    """Mean of the scale's body fat estimates of that day (``None`` without one)."""
    body_fat_trend_pct: float | None = None
    """Smoothed body fat (same method as the weight); ``None`` on days without a body fat estimate.

    The scale's single values jump by several percentage points, only this trend is meaningful.
    """


class WeightImportIn(ContractModel):
    """A CSV export to import (Samsung Health, openScale or a simple date/weight table)."""

    csv: str = Field(min_length=1, max_length=5_000_000)
    """File content."""


class WeightImport(ContractModel):
    """Result of a CSV import."""

    format: Literal["samsung_health", "openscale", "table"]
    imported: int
    duplicates: int
    """Rows skipped because the measurement exists already (same minute, or same day and weight)."""
    invalid: int
    """Unreadable rows or weights outside 20–400 kg."""
    first_day: date | None = None
    last_day: date | None = None


class WeightBatch(ContractModel):
    """Result of :meth:`BodyService.add_weights`."""

    imported: int
    duplicates: int
    """Measurements skipped because they exist already (same minute, or same day and weight)."""
    first_day: date | None = None
    last_day: date | None = None


class WeeklyRate(ContractModel):
    """Change of the trend weight per week."""

    weekly_rate_kg: float | None = None
    """kg per week over the last ``days`` days (negative = losing); ``None`` with too little data."""
    days: int


type PhotoPose = Literal["front", "side", "back"]
"""Pose of a progress photo."""

PHOTO_POSES: Final[tuple[PhotoPose, ...]] = ("front", "side", "back")
"""All poses in display order."""

PHOTO_INTERVAL_DAYS: Final = 7
"""A new round of progress photos is due this many days after the last photo."""

MAX_PHOTO_DATA_URL_CHARS: Final = 32 + 4 * -(-MAX_MEDIA_BYTES // 3)
"""Longest accepted data URL (base64 of the media store's size limit plus the ``data:`` prefix)."""


class PhotoIn(ContractModel):
    """A new progress photo."""

    pose: PhotoPose
    image: str = Field(max_length=MAX_PHOTO_DATA_URL_CHARS, pattern=r"^data:image/(jpeg|png|webp);base64,")
    """The photo as data URL (JPEG, PNG or WebP, at most 8 MB)."""
    day: date | None = None
    """Day of the photo (default: today); a photo of the same pose on that day is replaced."""


class ProgressPhoto(ContractModel):
    """A stored progress photo (the image itself: ``GET /api/body/photos/{id}/image``)."""

    id: str
    day: date
    pose: PhotoPose
    media_type: str
    """``image/jpeg``, ``image/png`` or ``image/webp``."""
    created_at: datetime


class PhotoStatus(ContractModel):
    """Whether a new round of progress photos is due."""

    due: bool
    """``True`` if the last photo is at least ``interval_days`` days old, or if there is no photo yet."""
    last_day: date | None = None
    """Day of the newest photo (any pose); ``None`` without photos."""
    days_since: int | None = None
    """Days since ``last_day``; ``None`` without photos."""
    interval_days: int = PHOTO_INTERVAL_DAYS


@dataclass(frozen=True, slots=True)
class PhotoFile:
    """Content of a progress photo.

    Attributes:
        data: Image bytes.
        media_type: ``image/jpeg``, ``image/png`` or ``image/webp``.
    """

    data: bytes
    media_type: str


type AssessmentDirection = Literal["besser", "gleich", "schlechter"]
"""How the body looks compared with the reference photos (``gleich`` without a reference)."""

type AssessmentRecommendation = Literal["diaet_weiter", "halten", "aufbau", "recomp"]
"""What to do next: continue the cut, maintain, switch to a lean bulk, or recomposition."""

ASSESSMENT_REFERENCE_DAYS: Final = 28
"""The reference photo of a pose is the newest one at least this many days older (else the first one)."""


class AssessmentIn(ContractModel):
    """Which photos to assess."""

    day: date | None = None
    """Day of the photos to assess (default: the newest photo day)."""


class PhotoAssessment(ContractModel):
    """A stored rough AI assessment of the progress photos of one day."""

    id: str
    day: date
    """Day of the assessed photos."""
    reference_day: date | None = None
    """Day of the comparison photos (the oldest if the poses differ); ``None`` without earlier photos."""
    kfa_von: float
    """Lower end of the rough body fat range in percent."""
    kfa_bis: float
    """Upper end of the rough body fat range in percent."""
    richtung: AssessmentDirection
    empfehlung: AssessmentRecommendation
    begruendung: str
    created_at: datetime


class BodyService(Protocol):
    """Weight measurements and trend."""

    async def add_weight(self, data: WeightIn) -> WeightMeasurement:
        """Store a measurement and publish ``body.weight_logged``."""
        ...

    async def delete_weight(self, measurement_id: str) -> None:
        """Delete a measurement.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def list_weights(
        self, start: date | None = None, end: date | None = None
    ) -> list[WeightMeasurement]:
        """Return measurements between ``start`` and ``end`` (inclusive), oldest first."""
        ...

    async def trend(self, start: date | None = None, end: date | None = None) -> list[TrendPoint]:
        """Return the trend per measured day between ``start`` and ``end`` (computed over all history).

        Each point also carries the scale's body fat of that day and its smoothed trend, where measured.
        """
        ...

    async def import_weights(self, data: WeightImportIn) -> WeightImport:
        """Import the measurements of a CSV export with source ``import``; duplicates are skipped.

        Raises:
            ValidationFailedError: If the file has no recognizable date and weight columns.
        """
        ...

    async def add_weights(self, items: Sequence[WeightIn]) -> WeightBatch:
        """Store several measurements (e.g. from a connected scale), skipping duplicates like the CSV import.

        A measurement is a duplicate of a stored one with the same minute, or with the same day and a weight
        within 0.05 kg. Only one ``body.weight_logged`` event is published, for the newest stored measurement.
        """
        ...

    async def weekly_rate(self, days: int = 14) -> WeeklyRate:
        """Return the change of the trend weight per week over the last ``days`` days."""
        ...

    async def add_photo(self, data: PhotoIn) -> ProgressPhoto:
        """Store a progress photo; an earlier photo of the same pose on the same day is replaced (and deleted).

        Raises:
            ValidationFailedError: If the image is no JPEG/PNG/WebP data URL or the day lies in the future.
            HalewiseError: With status 413 if the image is larger than the media store accepts.
        """
        ...

    async def list_photos(self, start: date | None = None, end: date | None = None) -> list[ProgressPhoto]:
        """Return the photos between ``start`` and ``end`` (inclusive), oldest day first, poses front/side/back."""
        ...

    async def read_photo(self, photo_id: str) -> PhotoFile:
        """Return the image of a photo (e.g. for an assessment by the coach).

        Raises:
            NotFoundError: If the photo or its file does not exist.
        """
        ...

    async def delete_photo(self, photo_id: str) -> None:
        """Delete a photo; its file is removed after the commit.

        Raises:
            NotFoundError: If it does not exist.
        """
        ...

    async def photo_status(self) -> PhotoStatus:
        """Return whether new photos are due (last photo at least :data:`PHOTO_INTERVAL_DAYS` days old)."""
        ...

    async def assess_photos(self, data: AssessmentIn) -> PhotoAssessment:
        """Let the model roughly assess the photos of a day against earlier ones and store the result.

        The model gets the day's photos, per pose a reference photo (the newest one at least
        :data:`ASSESSMENT_REFERENCE_DAYS` days older, else the first one), the weight trend and the scale's body fat
        trend (marked as unreliable). An earlier assessment of the same day is replaced.

        Raises:
            ValidationFailedError: If there are no photos (on that day).
            UnavailableError: If no model is usable (``LLMUnavailable``) or it gave no valid answer.
            RateLimitedError: If the model's usage limit is reached.
        """
        ...

    async def latest_assessment(self) -> PhotoAssessment | None:
        """Return the newest photo assessment (``None`` if there is none yet)."""
        ...

    async def list_assessments(
        self, start: date | None = None, end: date | None = None
    ) -> list[PhotoAssessment]:
        """Return the photo assessments between ``start`` and ``end`` (inclusive, by photo day), oldest first."""
        ...
