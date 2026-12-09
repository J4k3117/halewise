# SPDX-License-Identifier: AGPL-3.0-only

"""The weekly review: the coach writes it by itself into a new chat session (default: Sunday 19:00 local time).

The model gets the week's numbers from ``insights`` (:meth:`InsightService.week_review`) and answers once with a JSON
object (:class:`ReviewDraft`, no tools, no stored user message). The message shows a line of hard numbers per section
next to the model's assessment, so it stays correct even if the model writes little; the short conclusion (``fazit``)
is stored separately in ``coach_reviews`` for the start page.

Scheduling (:func:`due_week`): the newest scheduled moment that has passed decides the week; a week without a review
gets it at the next check, so a review missed while the app was down is written after the restart (only the latest
one, older weeks are skipped).

Prompt, headings and fallback texts are in the user's language; the JSON keys of :class:`ReviewDraft` stay fixed.
"""

from datetime import date, datetime, time, timedelta
from typing import Final

from pydantic import Field

from halewise.contracts.base import ContractModel
from halewise.core.i18n import DEFAULT_LANGUAGE, Language, Text, plural, tr
from halewise.modules.insights.ports import WeekReview

FIRST_CHECK_DELAY_S: Final = 60.0
"""Wait after the start before the first check (let the app settle)."""
CHECK_EVERY_S: Final = 60.0
"""How often the loop checks whether a review is due."""
RETRY_AFTER_FAILURE_S: Final = 1800.0
"""Pause after a failed review (model unavailable or usage limit) before the next try."""

TITLE: Final = Text("Weekly review week {week}", "Wochenrückblick KW {week}")
"""Title of the review's chat session (``{week}``: ISO week)."""

REVIEW_TASK: Final = Text(
    en="""
Your task now: you get in touch on your own with the weekly review for week {week} ({start} to {end}; \
{days} of 7 days have passed). The week's numbers are in the message as JSON. Answer with a JSON object (write all \
texts in English):
- fazit: 1–2 sentences, the most important thing of the week, addressed directly to the person.
- training, ernaehrung (nutrition), koerper (weight and body): 2–4 sentences of assessment each with concrete \
numbers from the data. Leave a field empty if there is no data for it (the part is null).
- punkte: exactly 3 concrete, actionable points for next week, one sentence each.
Do not make up numbers, only use those from the data. Tone: honest, friendly, motivating.
""",
    de="""
Aufgabe jetzt: Du meldest dich von dir aus mit dem Wochenrückblick für KW {week} ({start} bis {end}; \
{days} von 7 Tagen sind vorbei). Die Zahlen der Woche stehen in der Nachricht als JSON. Antworte mit einem \
JSON-Objekt:
- fazit: 1–2 Sätze, das Wichtigste der Woche, direkt an die Person gerichtet.
- training, ernaehrung, koerper: je 2–4 Sätze Einschätzung mit konkreten Zahlen aus den Daten. Lass ein Feld leer, \
wenn es dazu keine Daten gibt (Teil ist null).
- punkte: genau 3 konkrete, umsetzbare Punkte für nächste Woche, je ein Satz.
Erfinde keine Zahlen, nimm nur die aus den Daten. Ton: ehrlich, freundlich, motivierend.
""",
)
"""Task appended to the coach's system prompt for a weekly review."""

NUMBERS_HEADING: Final = Text("Numbers of the week (JSON):", "Zahlen der Woche (JSON):")
"""Starts the user message that carries the week's numbers."""

FALLBACK_POINTS: Final = (
    Text(
        "Schedule your training days for next week.", "Plane deine Trainingstage für nächste Woche fest ein."
    ),
    Text(
        "Log everything you eat every day – weekends included.",
        "Trag jeden Tag ein, was du isst – auch an Wochenenden.",
    ),
    Text(
        "Weigh yourself on at least four mornings after getting up.",
        "Wieg dich an mindestens vier Tagen morgens nach dem Aufstehen.",
    ),
)
"""Used where the model left a point empty."""


class ReviewDraft(ContractModel):
    """What the model answers for a weekly review."""

    fazit: str = Field(max_length=600)
    """1-2 sentences: the most important thing of the week."""
    training: str = Field(default="", max_length=1500)
    ernaehrung: str = Field(default="", max_length=1500)
    koerper: str = Field(default="", max_length=1500)
    punkte: list[str] = Field(min_length=3, max_length=3)
    """Exactly three concrete points for next week."""


# --------------------------------------------------------------------------------------------------
# Scheduling


def last_slot(now: datetime, weekday: int, at: time) -> datetime:
    """Return the newest scheduled moment at or before ``now`` (``now`` in the user's zone)."""
    day = now.date() - timedelta(days=(now.weekday() - weekday) % 7)
    slot = datetime.combine(day, at, tzinfo=now.tzinfo)
    return slot if slot <= now else slot - timedelta(days=7)


def reviewed_week(day: date) -> date:
    """Return the Monday of the week a review on ``day`` covers: Friday to Sunday its own, else the previous one."""
    monday = day - timedelta(days=day.weekday())
    return monday if day.weekday() >= 4 else monday - timedelta(days=7)


def due_week(now: datetime, weekday: int, at: time) -> date:
    """Return the Monday of the week whose review is due at ``now`` (local time)."""
    return reviewed_week(last_slot(now, weekday, at).date())


def iso_week(monday: date) -> str:
    """``2026-W46``."""
    year, week, _ = monday.isocalendar()
    return f"{year}-W{week:02d}"


# --------------------------------------------------------------------------------------------------
# Message


def _num(value: float, language: Language, digits: int = 0) -> str:
    """Number with thousands separator: ``1,234`` / ``81.4`` (English), ``1.234`` / ``81,4`` (German)."""
    text = f"{value:,.{digits}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".") if language == "de" else text


def _count(count: int, language: Language, en: tuple[str, str], de: tuple[str, str]) -> str:
    return f"{count} {tr(language, plural(count, *en), plural(count, *de))}"


def training_facts(review: WeekReview, language: Language = DEFAULT_LANGUAGE) -> str | None:
    """``3 of 4 workouts · 2 records`` / ``3 von 4 Einheiten · 2 Rekorde`` (``None`` without ``training``)."""
    training = review.training
    if training is None:
        return None
    of = tr(language, "of", "von")
    done = f"{training.workouts} {of} {training.planned}" if training.planned else str(training.workouts)
    single = training.workouts == 1 and not training.planned
    parts = [
        f"{done} {tr(language, 'workout' if single else 'workouts', 'Einheit' if single else 'Einheiten')}"
    ]
    if training.records:
        parts.append(_count(len(training.records), language, ("record", "records"), ("Rekord", "Rekorde")))
    return " · ".join(parts)


def nutrition_facts(review: WeekReview, language: Language = DEFAULT_LANGUAGE) -> str | None:
    """``5 of 7 days logged · avg 2,150 kcal (goal 2,200) · protein goal on 4 days`` (or German)."""
    nutrition = review.nutrition
    if nutrition is None:
        return None
    parts = [
        tr(
            language,
            f"{nutrition.days_logged} of {review.days_elapsed} days logged",
            f"{nutrition.days_logged} von {review.days_elapsed} Tagen erfasst",
        )
    ]
    if nutrition.avg_kcal is not None:
        avg, goal = _num(nutrition.avg_kcal, language), _num(nutrition.budget.kcal, language)
        parts.append(tr(language, f"avg {avg} kcal (goal {goal})", f"Ø {avg} kcal (Ziel {goal})"))
    if nutrition.days_logged:
        days = nutrition.protein_goal_days
        parts.append(tr(language, f"protein goal on {days} days", f"Protein-Ziel an {days} Tagen"))
    return " · ".join(parts)


def weight_facts(review: WeekReview, language: Language = DEFAULT_LANGUAGE) -> str | None:
    """``Trend 82.1 → 81.6 kg (-0.5 kg) · 5 measurements`` (German with decimal commas)."""
    weight = review.weight
    if weight is None:
        return None
    parts: list[str] = []
    if weight.start_kg is not None and weight.end_kg is not None and weight.change_kg is not None:
        sign = "+" if weight.change_kg > 0 else ""
        start, end = _num(weight.start_kg, language, 1), _num(weight.end_kg, language, 1)
        parts.append(f"Trend {start} → {end} kg ({sign}{_num(weight.change_kg, language, 1)} kg)")
    parts.append(
        _count(weight.measurements, language, ("measurement", "measurements"), ("Messung", "Messungen"))
    )
    return " · ".join(parts)


def fallback_summary(review: WeekReview, language: Language = DEFAULT_LANGUAGE) -> str:
    """A plain conclusion from the numbers, used when the model wrote none."""
    facts = [
        fact
        for fact in (
            training_facts(review, language),
            nutrition_facts(review, language),
            weight_facts(review, language),
        )
        if fact
    ]
    week = tr(language, f"Week {review.iso_week}", f"KW {review.iso_week}")
    empty = tr(language, "no data this week", "keine Daten in dieser Woche")
    return f"{week}: " + ("; ".join(facts) if facts else empty) + "."


def summary_of(draft: ReviewDraft, review: WeekReview, language: Language = DEFAULT_LANGUAGE) -> str:
    """The stored conclusion: the model's ``fazit``, else :func:`fallback_summary`."""
    return " ".join(draft.fazit.split()) or fallback_summary(review, language)


def render_review(draft: ReviewDraft, review: WeekReview, language: Language = DEFAULT_LANGUAGE) -> str:
    """Return the review message (plain text with short headings; sections of switched-off modules are left out)."""
    blocks = [f"{tr(language, 'Summary', 'Fazit')}: {summary_of(draft, review, language)}"]
    sections = (
        ("Training", training_facts(review, language), draft.training),
        (tr(language, "Nutrition", "Ernährung"), nutrition_facts(review, language), draft.ernaehrung),
        (
            tr(language, "Weight and body", "Gewicht und Körper"),
            weight_facts(review, language),
            draft.koerper,
        ),
    )
    for heading, facts, text in sections:
        if facts is None:
            continue
        lines = [heading, facts]
        if text.strip():
            lines.append(text.strip())
        blocks.append("\n".join(lines))
    points = [
        " ".join(point.split()) or fallback.get(language)
        for point, fallback in zip(draft.punkte, FALLBACK_POINTS, strict=False)
    ]
    heading = tr(language, "3 points for next week", "3 Punkte für nächste Woche")
    blocks.append(heading + "\n" + "\n".join(f"{n}. {point}" for n, point in enumerate(points, 1)))
    return "\n\n".join(blocks)


def review_task(review: WeekReview, language: Language = DEFAULT_LANGUAGE) -> str:
    """The task appended to the coach's system prompt."""
    if language == "de":
        start, end = f"{review.week_start:%d.%m.}", f"{review.week_end:%d.%m.%Y}"
    else:
        start, end = f"{review.week_start:%Y-%m-%d}", f"{review.week_end:%Y-%m-%d}"
    return REVIEW_TASK.get(language).format(
        week=review.iso_week, start=start, end=end, days=review.days_elapsed
    )
