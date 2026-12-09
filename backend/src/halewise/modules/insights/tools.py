# SPDX-License-Identifier: AGPL-3.0-only

"""Assistant tools of the ``insights`` module (names ``insights_<verb>``, see ``halewise.core.tools``)."""

from datetime import date

from pydantic import BaseModel, Field

from halewise.contracts.tools import ToolResult
from halewise.core.i18n import Language, decimal, tr
from halewise.core.runtime import Scope
from halewise.core.tools import ToolSpec
from halewise.modules.insights.ports import InsightService, WeekReview


class OverviewArgs(BaseModel):
    """Arguments of ``insights_get_overview`` (none)."""


class WeekArgs(BaseModel):
    """Arguments of ``insights_get_week``."""

    week_start: date | None = Field(
        default=None,
        description="Any day of the wanted week (ISO date); default: the current week. Weeks run Monday to Sunday.",
    )


def _kg(value: float, language: Language) -> str:
    text = decimal(value, language)
    return text if text.startswith("-") else "+" + text


def week_summary(review: WeekReview, language: Language) -> str:
    """Return a one-line summary of a week in ``language``."""
    parts = [tr(language, f"Week {review.iso_week}", f"KW {review.iso_week}")]
    if review.training is not None:
        planned = f"/{review.training.planned}" if review.training.planned is not None else ""
        done = f"{review.training.workouts}{planned}"
        parts.append(tr(language, f"{done} workouts", f"{done} Trainings"))
    if review.nutrition is not None:
        logged = f"{review.nutrition.days_logged}/{review.days_elapsed}"
        parts.append(tr(language, f"food logged on {logged} days", f"Essen an {logged} Tagen erfasst"))
    if review.weight is not None and review.weight.change_kg is not None:
        parts.append(f"Trend {_kg(review.weight.change_kg, language)} kg")
    return " · ".join(parts)


async def get_overview(scope: Scope, _args: OverviewArgs) -> ToolResult:
    """Report the current week: volume per muscle group, nutrition and weight trend."""
    lang = await scope.language()
    dashboard = await scope.service(InsightService).dashboard()
    workouts = dashboard.workouts_week
    return ToolResult(
        summary=tr(lang, f"Week overview: {workouts} workouts", f"Wochenüberblick: {workouts} Trainings"),
        data=dashboard.model_dump(mode="json"),
        link="/",
    )


async def get_week(scope: Scope, args: WeekArgs) -> ToolResult:
    """Report all important numbers of one week (for the weekly review)."""
    lang = await scope.language()
    review = await scope.service(InsightService).week_review(args.week_start)
    return ToolResult(summary=week_summary(review, lang), data=review.model_dump(mode="json"), link="/")


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="insights_get_overview",
        description=(
            "Get the user's current week (Monday to today): working sets per muscle group with body region and "
            "traffic light (limits per group, mostly 10-20 per week), finished workouts, kcal and macros per day, "
            "budget and the weight trend of the last 30 days. Use it to give advice."
        ),
        input_model=OverviewArgs,
        handler=get_overview,
    ),
    ToolSpec(
        name="insights_get_week",
        description=(
            "Get all important numbers of one week (Monday to Sunday, default the current one) for a weekly review: "
            "workouts done vs. planned, working sets per muscle group against their limits, new personal records, "
            "exercises with progress or stagnation, days with food logged, average kcal and macros vs. budget, days "
            "the protein goal was reached, and the trend weight change (kg/week) compared with the previous week."
        ),
        input_model=WeekArgs,
        handler=get_week,
    ),
)
