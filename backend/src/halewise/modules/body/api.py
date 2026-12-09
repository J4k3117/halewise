# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``body`` module (mounted at ``/api``)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.core.media import MEDIA_EXTENSIONS
from halewise.modules.body.ports import (
    AssessmentIn,
    BodyService,
    PhotoAssessment,
    PhotoIn,
    PhotoStatus,
    ProgressPhoto,
    TrendPoint,
    WeeklyRate,
    WeightImport,
    WeightImportIn,
    WeightIn,
    WeightMeasurement,
)

router = APIRouter(
    prefix="/body", tags=["body"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES
)


def get_service(scope: ScopeDep) -> BodyService:
    """Return the body service of the request's scope."""
    return scope.service(BodyService)


ServiceDep = Annotated[BodyService, Depends(get_service)]

PHOTO_CACHE_CONTROL = "private, max-age=31536000, immutable"
"""A photo's image never changes under its ID (retaking a photo stores a new one), so browsers may keep it."""


@router.get("/weights")
async def list_weights(
    service: ServiceDep,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> list[WeightMeasurement]:
    """List scale weights, oldest first."""
    return await service.list_weights(start, end)


@router.post("/weights", status_code=status.HTTP_201_CREATED)
async def add_weight(service: ServiceDep, data: WeightIn) -> WeightMeasurement:
    """Record a scale weight."""
    return await service.add_weight(data)


@router.delete("/weights/{measurement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_weight(service: ServiceDep, measurement_id: str) -> None:
    """Delete a scale weight."""
    await service.delete_weight(measurement_id)


@router.get("/trend")
async def trend(
    service: ServiceDep,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> list[TrendPoint]:
    """Trend weight per measured day."""
    return await service.trend(start, end)


@router.post("/weights/import")
async def import_weights(service: ServiceDep, data: WeightImportIn) -> WeightImport:
    """Import a CSV export (Samsung Health, openScale or date/weight table); duplicates are skipped."""
    return await service.import_weights(data)


@router.get("/rate")
async def get_weekly_rate(service: ServiceDep, days: Annotated[int, Query(ge=7, le=90)] = 14) -> WeeklyRate:
    """Change of the trend weight per week over the last ``days`` days."""
    return await service.weekly_rate(days)


@router.get("/photos")
async def list_photos(
    service: ServiceDep,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> list[ProgressPhoto]:
    """List progress photos, oldest day first (poses front, side, back)."""
    return await service.list_photos(start, end)


@router.post("/photos", status_code=status.HTTP_201_CREATED)
async def add_photo(service: ServiceDep, data: PhotoIn) -> ProgressPhoto:
    """Store a progress photo (data URL); a photo of the same pose on the same day is replaced."""
    return await service.add_photo(data)


@router.get("/photos/status")
async def get_photo_status(service: ServiceDep) -> PhotoStatus:
    """Whether new progress photos are due (last photo at least 7 days old)."""
    return await service.photo_status()


@router.post("/photos/assess", status_code=status.HTTP_201_CREATED)
async def assess_photos(service: ServiceDep, data: AssessmentIn | None = None) -> PhotoAssessment:
    """Let the configured model roughly assess the photos of a day (default: the newest) against earlier ones.

    The photos are sent to the model of the role ``coach``. An earlier assessment of the same day is replaced.
    """
    return await service.assess_photos(data or AssessmentIn())


@router.get("/assessments")
async def list_assessments(
    service: ServiceDep,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> list[PhotoAssessment]:
    """List the photo assessments, oldest first."""
    return await service.list_assessments(start, end)


@router.get(
    "/photos/{photo_id}/image",
    response_class=Response,
    responses={200: {"content": {media_type: {} for media_type in MEDIA_EXTENSIONS}}},
)
async def get_photo_image(service: ServiceDep, photo_id: str) -> Response:
    """The image of a progress photo (JPEG, PNG or WebP)."""
    photo = await service.read_photo(photo_id)
    return Response(
        content=photo.data, media_type=photo.media_type, headers={"Cache-Control": PHOTO_CACHE_CONTROL}
    )


@router.delete("/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_photo(service: ServiceDep, photo_id: str) -> None:
    """Delete a progress photo and its image file."""
    await service.delete_photo(photo_id)
