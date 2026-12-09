# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.body.ports.BodyService`."""

import base64
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import NamedTuple

from sqlalchemy import case, delete, func, select

from halewise.contracts.events import WeightLogged
from halewise.core.clock import local_date
from halewise.core.errors import NotFoundError, UnavailableError, ValidationFailedError
from halewise.core.i18n import Text
from halewise.core.ids import is_uuid
from halewise.core.runtime import Scope
from halewise.modules.body.assessment import (
    AssessmentDraft,
    demo_draft,
    format_day,
    pick_photos,
    system_prompt,
    user_message,
)
from halewise.modules.body.csv_import import CsvImportError, parse_weight_csv
from halewise.modules.body.models import BodyAssessment, BodyPhoto, BodyWeight
from halewise.modules.body.ports import (
    ASSESSMENT_REFERENCE_DAYS,
    PHOTO_INTERVAL_DAYS,
    PHOTO_POSES,
    AssessmentIn,
    PhotoAssessment,
    PhotoFile,
    PhotoIn,
    PhotoStatus,
    ProgressPhoto,
    TrendPoint,
    WeeklyRate,
    WeightBatch,
    WeightImport,
    WeightImportIn,
    WeightIn,
    WeightMeasurement,
    WeightSource,
)
from halewise.modules.body.trend import RATE_DAYS, compute_trend, weekly_rate, with_body_fat
from halewise.modules.llm.ports import LLM, ChatMessage


class _Item(NamedTuple):
    """A measurement waiting to be stored by :meth:`BodyServiceImpl._store_batch`."""

    measured_at: datetime
    weight_kg: float
    source: WeightSource
    note: str | None = None
    body_fat_pct: float | None = None


def _fat(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def _to_dto(row: BodyWeight) -> WeightMeasurement:
    return WeightMeasurement(
        id=row.id,
        weight_kg=row.weight_kg,
        measured_at=row.measured_at,
        day=row.day,
        source=row.source,  # pyright: ignore[reportArgumentType] - stored values are WeightSource literals
        note=row.note,
        body_fat_pct=row.body_fat_pct,
    )


_POSE_ORDER = case({pose: index for index, pose in enumerate(PHOTO_POSES)}, value=BodyPhoto.pose)
"""Sort key of the poses: front, side, back."""


def _photo_dto(row: BodyPhoto) -> ProgressPhoto:
    return ProgressPhoto(
        id=row.id,
        day=row.day,
        pose=row.pose,  # pyright: ignore[reportArgumentType] - stored values are PhotoPose literals
        media_type=row.media_type,
        created_at=row.created_at,
    )


def _assessment_dto(row: BodyAssessment) -> PhotoAssessment:
    return PhotoAssessment(
        id=row.id,
        day=row.day,
        reference_day=row.reference_day,
        kfa_von=row.kfa_von,
        kfa_bis=row.kfa_bis,
        richtung=row.richtung,  # pyright: ignore[reportArgumentType] - stored values are AssessmentDirection
        empfehlung=row.empfehlung,  # pyright: ignore[reportArgumentType] - stored values are recommendations
        begruendung=row.begruendung,
        created_at=row.created_at,
    )


class BodyServiceImpl:
    """Body weight backed by the ``body_weights`` table."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    async def add_weight(self, data: WeightIn) -> WeightMeasurement:
        """Store a measurement and publish ``body.weight_logged``."""
        measured_at = data.measured_at or self._scope.clock.now()
        row = BodyWeight(
            measured_at=measured_at,
            day=local_date(measured_at, self._scope.zone),
            weight_kg=round(data.weight_kg, 2),
            source=data.source,
            note=data.note,
            body_fat_pct=_fat(data.body_fat_pct),
        )
        self._scope.session.add(row)
        await self._scope.session.flush()
        await self._scope.bus.publish(WeightLogged(measurement_id=row.id, day=row.day))
        return _to_dto(row)

    async def delete_weight(self, measurement_id: str) -> None:
        """Delete a measurement."""
        result = await self._scope.session.execute(
            delete(BodyWeight).where(BodyWeight.id == measurement_id).returning(BodyWeight.id)
        )
        if result.first() is None:
            raise NotFoundError(Text("This measurement does not exist.", "Diese Messung gibt es nicht."))

    async def list_weights(
        self, start: date | None = None, end: date | None = None
    ) -> list[WeightMeasurement]:
        """Return measurements between ``start`` and ``end`` (inclusive), oldest first."""
        query = select(BodyWeight).order_by(BodyWeight.measured_at)
        if start is not None:
            query = query.where(BodyWeight.day >= start)
        if end is not None:
            query = query.where(BodyWeight.day <= end)
        rows = (await self._scope.session.scalars(query)).all()
        return [_to_dto(row) for row in rows]

    async def trend(self, start: date | None = None, end: date | None = None) -> list[TrendPoint]:
        """Return the trend per measured day; computed over the whole history so the start is stable."""
        rows = (
            await self._scope.session.execute(
                select(BodyWeight.day, BodyWeight.weight_kg, BodyWeight.body_fat_pct)
            )
        ).all()
        points = with_body_fat(
            compute_trend((row.day, row.weight_kg) for row in rows),
            ((row.day, row.body_fat_pct) for row in rows if row.body_fat_pct is not None),
        )
        return [
            point
            for point in points
            if (start is None or point.day >= start) and (end is None or point.day <= end)
        ]

    async def import_weights(self, data: WeightImportIn) -> WeightImport:
        """Import the measurements of a CSV export with source ``import``; duplicates are skipped.

        A row is a duplicate of a stored (or earlier imported) measurement with the same minute, or with the same
        day and a weight within 0.05 kg (the same scale reading typed in by hand). Only one
        ``body.weight_logged`` event is published, for the newest imported measurement.
        """
        try:
            parsed = parse_weight_csv(data.csv, self._scope.zone)
        except CsvImportError as error:
            raise ValidationFailedError(error.text) from error
        batch = await self._store_batch(
            [_Item(item.measured_at, item.weight_kg, "import") for item in parsed.weights]
        )
        return WeightImport(
            format=parsed.format,
            imported=batch.imported,
            duplicates=batch.duplicates,
            invalid=parsed.invalid,
            first_day=batch.first_day,
            last_day=batch.last_day,
        )

    async def add_weights(self, items: Sequence[WeightIn]) -> WeightBatch:
        """Store several measurements, skipping duplicates (same minute, or same day and weight ±0.05 kg)."""
        now = self._scope.clock.now()
        return await self._store_batch(
            [
                _Item(
                    item.measured_at or now, item.weight_kg, item.source, item.note, _fat(item.body_fat_pct)
                )
                for item in items
            ]
        )

    async def _store_batch(self, items: Sequence[_Item]) -> WeightBatch:
        """Store measurements oldest first, skip duplicates and publish one event for the newest stored one."""
        rows = (
            await self._scope.session.execute(
                select(BodyWeight.measured_at, BodyWeight.day, BodyWeight.weight_kg)
            )
        ).all()
        minutes = {row.measured_at.replace(second=0, microsecond=0) for row in rows}
        by_day: dict[date, list[float]] = {}
        for row in rows:
            by_day.setdefault(row.day, []).append(row.weight_kg)
        stored: list[BodyWeight] = []
        duplicates = 0
        for measured_at, weight_kg, source, note, body_fat_pct in sorted(
            items, key=lambda item: item.measured_at
        ):
            minute = measured_at.replace(second=0, microsecond=0)
            day = local_date(measured_at, self._scope.zone)
            if minute in minutes or any(abs(weight - weight_kg) < 0.05 for weight in by_day.get(day, [])):
                duplicates += 1
                continue
            row = BodyWeight(
                measured_at=measured_at,
                day=day,
                weight_kg=weight_kg,
                source=source,
                note=note,
                body_fat_pct=body_fat_pct,
            )
            self._scope.session.add(row)
            stored.append(row)
            minutes.add(minute)
            by_day.setdefault(day, []).append(weight_kg)
        await self._scope.session.flush()
        if stored:
            newest = stored[-1]
            await self._scope.bus.publish(WeightLogged(measurement_id=newest.id, day=newest.day))
        return WeightBatch(
            imported=len(stored),
            duplicates=duplicates,
            first_day=stored[0].day if stored else None,
            last_day=stored[-1].day if stored else None,
        )

    async def weekly_rate(self, days: int = RATE_DAYS) -> WeeklyRate:
        """Return the change of the trend weight per week over the last ``days`` days."""
        return WeeklyRate(weekly_rate_kg=weekly_rate(await self.trend(), days), days=days)

    async def add_photo(self, data: PhotoIn) -> ProgressPhoto:
        """Store a progress photo; an earlier photo of the same pose on the same day is replaced.

        The file is saved before the row is written; replaced files are deleted only after the commit.
        """
        today = self._scope.today()
        day = data.day or today
        if day > today:
            raise ValidationFailedError(
                Text("A photo cannot be in the future.", "Ein Foto kann nicht in der Zukunft liegen.")
            )
        media = self._scope.media("body")
        stored = await media.save_data_url(data.image)
        session = self._scope.session
        try:
            replaced = await session.scalars(
                delete(BodyPhoto)
                .where(BodyPhoto.day == day, BodyPhoto.pose == data.pose)
                .returning(BodyPhoto.media_id)
            )
            replaced_ids = list(replaced)
            row = BodyPhoto(day=day, pose=data.pose, media_id=stored.id, media_type=stored.media_type)
            session.add(row)
            await session.flush()
            await session.refresh(row, ["created_at"])
        except BaseException:
            await media.delete(stored.id)
            raise
        for media_id in replaced_ids:
            self._delete_file_after_commit(media_id)
        return _photo_dto(row)

    async def list_photos(self, start: date | None = None, end: date | None = None) -> list[ProgressPhoto]:
        """Return the photos between ``start`` and ``end`` (inclusive), oldest day first, poses front/side/back."""
        query = select(BodyPhoto).order_by(BodyPhoto.day, _POSE_ORDER)
        if start is not None:
            query = query.where(BodyPhoto.day >= start)
        if end is not None:
            query = query.where(BodyPhoto.day <= end)
        rows = (await self._scope.session.scalars(query)).all()
        return [_photo_dto(row) for row in rows]

    async def read_photo(self, photo_id: str) -> PhotoFile:
        """Return the image of a photo."""
        row = await self._get_photo(photo_id)
        data, media_type = await self._scope.media("body").read(row.media_id)
        return PhotoFile(data=data, media_type=media_type)

    async def delete_photo(self, photo_id: str) -> None:
        """Delete a photo; its file is removed after the commit."""
        row = await self._get_photo(photo_id)
        await self._scope.session.delete(row)
        await self._scope.session.flush()
        self._delete_file_after_commit(row.media_id)

    async def photo_status(self) -> PhotoStatus:
        """Return whether new photos are due (last photo at least ``PHOTO_INTERVAL_DAYS`` days old)."""
        last_day = await self._scope.session.scalar(select(func.max(BodyPhoto.day)))
        if last_day is None:
            return PhotoStatus(due=True)
        days_since = (self._scope.today() - last_day).days
        return PhotoStatus(due=days_since >= PHOTO_INTERVAL_DAYS, last_day=last_day, days_since=days_since)

    async def assess_photos(self, data: AssessmentIn) -> PhotoAssessment:
        """Let the model roughly assess the photos of a day against earlier ones; replaces that day's assessment.

        The model is asked before anything is written, so a failing model leaves nothing behind.
        """
        if not self._scope.has_service(LLM):
            raise UnavailableError(
                Text(
                    'The assessment needs the "llm" module.',
                    "Für die Einschätzung fehlt das Modul „llm“.",
                )
            )
        photos = await self.list_photos()
        if not photos:
            raise ValidationFailedError(
                Text("There are no photos to assess yet.", "Es gibt noch keine Fotos zum Einschätzen.")
            )
        day = data.day or photos[-1].day
        current, references = pick_photos(photos, day)
        if not current:
            raise ValidationFailedError(
                Text(
                    f"There are no photos on {format_day(day, 'en')}.",
                    f"Am {format_day(day, 'de')} gibt es keine Fotos.",
                )
            )
        language = await self._scope.language()
        reference_day = min(photo.day for photo in references) if references else None
        points = await self.trend(reference_day or day - timedelta(days=ASSESSMENT_REFERENCE_DAYS), day)
        previous = await self._scope.session.scalar(
            select(BodyAssessment)
            .where(BodyAssessment.day < day)
            .order_by(BodyAssessment.day.desc())
            .limit(1)
        )
        message = ChatMessage(
            role="user",
            content=user_message(
                current,
                references,
                points,
                _assessment_dto(previous) if previous is not None else None,
                language,
            ),
            images=[await self._photo_data_url(photo.id) for photo in (*current, *references)],
        )
        answer = await self._scope.service(LLM).complete_json(
            system_prompt(language), [message], AssessmentDraft.model_json_schema(), role="coach"
        )
        draft = AssessmentDraft.model_validate(answer)
        if self._scope.settings.uses_fakes and not draft.begruendung.strip():
            draft = demo_draft(
                language
            )  # the fake model's minimal object; show a readable example in the demo
        low, high = sorted((round(draft.kfa_von, 1), round(draft.kfa_bis, 1)))
        session = self._scope.session
        await session.execute(delete(BodyAssessment).where(BodyAssessment.day == day))
        row = BodyAssessment(
            day=day,
            reference_day=reference_day,
            kfa_von=low,
            kfa_bis=high,
            richtung=draft.richtung if references else "gleich",
            empfehlung=draft.empfehlung,
            begruendung=draft.begruendung.strip(),
        )
        session.add(row)
        await session.flush()
        await session.refresh(row, ["created_at"])
        return _assessment_dto(row)

    async def latest_assessment(self) -> PhotoAssessment | None:
        """Return the newest photo assessment (``None`` if there is none yet)."""
        row = await self._scope.session.scalar(
            select(BodyAssessment).order_by(BodyAssessment.day.desc()).limit(1)
        )
        return _assessment_dto(row) if row is not None else None

    async def list_assessments(
        self, start: date | None = None, end: date | None = None
    ) -> list[PhotoAssessment]:
        """Return the photo assessments between ``start`` and ``end`` (inclusive, by photo day), oldest first."""
        query = select(BodyAssessment).order_by(BodyAssessment.day)
        if start is not None:
            query = query.where(BodyAssessment.day >= start)
        if end is not None:
            query = query.where(BodyAssessment.day <= end)
        rows = (await self._scope.session.scalars(query)).all()
        return [_assessment_dto(row) for row in rows]

    async def _photo_data_url(self, photo_id: str) -> str:
        photo = await self.read_photo(photo_id)
        return f"data:{photo.media_type};base64,{base64.b64encode(photo.data).decode()}"

    async def _get_photo(self, photo_id: str) -> BodyPhoto:
        row = await self._scope.session.get(BodyPhoto, photo_id) if is_uuid(photo_id) else None
        if row is None:
            raise NotFoundError(Text("This photo does not exist.", "Dieses Foto gibt es nicht."))
        return row

    def _delete_file_after_commit(self, media_id: str) -> None:
        media = self._scope.media("body")

        async def remove() -> None:
            await media.delete(media_id)

        self._scope.on_commit(remove)
