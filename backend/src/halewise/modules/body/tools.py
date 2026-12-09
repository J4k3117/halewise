# SPDX-License-Identifier: AGPL-3.0-only

"""Assistant tools of the ``body`` module (names ``body_<verb>``, see ``halewise.core.tools``)."""

from datetime import date

from pydantic import BaseModel, Field

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.i18n import Language, decimal, tr
from halewise.core.runtime import Scope
from halewise.core.tools import ToolSpec
from halewise.modules.body.assessment import summary as assessment_summary
from halewise.modules.body.ports import BodyService, TrendPoint, WeightIn


class AddWeightArgs(BaseModel):
    """Arguments of ``body_add_weight``."""

    weight_kg: float = Field(gt=20, lt=400, description="Scale weight in kilograms.")
    note: str | None = Field(default=None, description="Optional note, e.g. 'after training'.")
    body_fat_pct: float | None = Field(
        default=None,
        gt=2,
        lt=75,
        description="Body fat in percent shown by the scale, only if the user names it.",
    )


class DeleteWeightArgs(BaseModel):
    """Arguments of ``body_delete_weight``."""

    measurement_id: str = Field(description="ID returned by body_add_weight.")


class TrendArgs(BaseModel):
    """Arguments of ``body_get_trend``."""

    days: int = Field(default=30, ge=1, le=730, description="How many days back to report.")


class ProgressArgs(BaseModel):
    """Arguments of ``body_get_progress``."""

    count: int = Field(
        default=3, ge=1, le=12, description="How many of the latest photo assessments to report."
    )


def _trend_summary(points: list[TrendPoint], language: Language) -> str:
    kg = decimal(points[-1].trend_kg, language)
    summary = tr(language, f"Trend weight {kg} kg", f"Trendgewicht {kg} kg")
    fat = next(
        (point.body_fat_trend_pct for point in reversed(points) if point.body_fat_trend_pct is not None), None
    )
    if fat is not None:
        pct = decimal(fat, language)
        summary += tr(
            language,
            f", body fat trend {pct} % (scale estimate)",
            f", Körperfett-Trend {pct} % (Waagen-Schätzung)",
        )
    return summary


async def add_weight(scope: Scope, args: AddWeightArgs) -> ToolResult:
    """Record the user's scale weight."""
    lang = await scope.language()
    stored = await scope.service(BodyService).add_weight(
        WeightIn(weight_kg=args.weight_kg, note=args.note, body_fat_pct=args.body_fat_pct, source="chat")
    )
    return ToolResult(
        summary=tr(
            lang,
            f"Weight {decimal(stored.weight_kg, lang)} kg logged",
            f"Gewicht {decimal(stored.weight_kg, lang)} kg eingetragen",
        ),
        data={"measurementId": stored.id, "weightKg": stored.weight_kg, "day": stored.day.isoformat()},
        undo=ToolCall(name="body_delete_weight", arguments={"measurement_id": stored.id}),
        link="/weight",
    )


async def delete_weight(scope: Scope, args: DeleteWeightArgs) -> ToolResult:
    """Delete a measurement (the undo of ``body_add_weight``)."""
    await scope.service(BodyService).delete_weight(args.measurement_id)
    lang = await scope.language()
    return ToolResult(summary=tr(lang, "Weight entry deleted", "Gewichtseintrag gelöscht"), link="/weight")


async def get_trend(scope: Scope, args: TrendArgs) -> ToolResult:
    """Report scale and trend weight of the recent days."""
    start = date.fromordinal(scope.today().toordinal() - args.days + 1)
    points = await scope.service(BodyService).trend(start)
    lang = await scope.language()
    if not points:
        return ToolResult(summary=tr(lang, "No weight data in the period", "Keine Gewichtsdaten im Zeitraum"))
    return ToolResult(
        summary=_trend_summary(points, lang),
        data={"points": [point.model_dump(mode="json", exclude_none=True) for point in points]},
        link="/weight",
    )


async def get_progress(scope: Scope, args: ProgressArgs) -> ToolResult:
    """Report the latest rough photo assessments and whether new progress photos are due."""
    lang = await scope.language()
    service = scope.service(BodyService)
    status = await service.photo_status()
    assessments = (await service.list_assessments())[-args.count :]
    if assessments:
        text = assessment_summary(assessments[-1], lang)
    elif status.last_day is not None:
        text = tr(
            lang, "No assessment of the progress photos yet", "Noch keine Einschätzung der Fortschrittsfotos"
        )
    else:
        text = tr(lang, "No progress photos yet", "Noch keine Fortschrittsfotos")
    if status.due:
        text += tr(lang, "; new photos are due", "; neue Fotos sind fällig")
    return ToolResult(
        summary=text,
        data={
            "photoStatus": status.model_dump(mode="json", exclude_none=True),
            "assessments": [
                item.model_dump(mode="json", exclude_none=True, exclude={"id", "created_at"})
                for item in reversed(assessments)
            ],
        },
        link="/weight",
    )


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="body_add_weight",
        description="Record the user's current body (scale) weight in kg.",
        input_model=AddWeightArgs,
        handler=add_weight,
        mutates=True,
    ),
    ToolSpec(
        name="body_delete_weight",
        description="Delete a body weight measurement by its ID.",
        input_model=DeleteWeightArgs,
        handler=delete_weight,
        mutates=True,
    ),
    ToolSpec(
        name="body_get_trend",
        description=(
            "Get daily scale weight and smoothed trend weight for the last N days. Where the scale estimated body "
            "fat, a point also has bodyFatPct and its smoothed bodyFatTrendPct; this bioimpedance estimate is "
            "unreliable day to day, only the trend over weeks is meaningful."
        ),
        input_model=TrendArgs,
        handler=get_trend,
    ),
    ToolSpec(
        name="body_get_progress",
        description=(
            "Get the latest rough AI assessments of the user's progress photos (newest first: photo day, reference "
            "day, body fat range kfaVon-kfaBis in percent, richtung besser/gleich/schlechter, empfehlung "
            "diaet_weiter/halten/aufbau/recomp, short reason in the user's language) and whether new photos are due. The "
            "assessments are rough estimates from photos; use them for the decision cut vs. bulk, not as exact values."
        ),
        input_model=ProgressArgs,
        handler=get_progress,
    ),
)
