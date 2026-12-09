# SPDX-License-Identifier: AGPL-3.0-only

"""Rough AI assessment of the progress photos: choice of the photos, prompt and the model's answer.

The model gets the photos of one day, per pose a reference photo (about four weeks older, else the first one), the
weight trend and the scale's body fat trend (bioimpedance, explicitly marked as unreliable). It answers with a rough
body fat range, the direction compared with the reference and a recommendation: keep cutting, maintain, bulk or
recomp. Deliberately rough, like a look in the mirror with a comparison.

Prompt and texts exist in English and German (``language``); the answer codes (``richtung``, ``empfehlung``) stay
the stored German codes in both languages.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Final

from pydantic import Field

from halewise.contracts.base import ContractModel
from halewise.core.i18n import Language, Text, decimal, tr
from halewise.modules.body.ports import (
    ASSESSMENT_REFERENCE_DAYS,
    AssessmentDirection,
    AssessmentRecommendation,
    PhotoAssessment,
    PhotoPose,
    ProgressPhoto,
    TrendPoint,
)


class AssessmentDraft(ContractModel):
    """What the model answers (JSON schema of :meth:`LLM.complete_json`)."""

    kfa_von: float = Field(ge=3, le=60)
    """Lower end of the estimated body fat range in percent."""
    kfa_bis: float = Field(ge=3, le=60)
    """Upper end of the estimated body fat range in percent."""
    richtung: AssessmentDirection
    """Change compared with the reference photos (``gleich`` without reference photos)."""
    empfehlung: AssessmentRecommendation
    """``diaet_weiter`` (keep cutting), ``halten`` (maintain), ``aufbau`` (lean bulk) or ``recomp``."""
    begruendung: str = Field(max_length=600)
    """2-3 short sentences in the user's language: what is visible and why this recommendation."""


SYSTEM_PROMPT: Final = Text(
    en="""\
You are an experienced fitness coach and give a rough assessment of progress photos – like a trained look in the
mirror, only with a comparison. Above all, the user wants to decide: keep cutting, maintain or switch to a bulk.

Answer with exactly one JSON object:
- kfaVon, kfaBis: rough body fat range in percent, estimated from the current photos (3 to 5 percentage points wide).
- richtung: current photos compared with the reference photos of the same pose: "besser" (leaner, more defined or
  more muscle at the same fat), "gleich" or "schlechter". Without reference photos always "gleich".
- empfehlung: "diaet_weiter" (there is still visible fat to lose and the diet is working), "halten" (a break at
  maintenance calories, e.g. after a long diet or when nothing changes any more), "aufbau" (lean enough for a clean
  bulk with a small surplus) or "recomp" (lose fat and gain muscle at the same time, calories around maintenance,
  e.g. at medium body fat and little training experience).
- begruendung: 2–3 short sentences in English, addressing the user directly: what the photos show and why this
  recommendation.

Rely mainly on the photos. The trend weight helps with the direction. The scale's body fat value is a bioimpedance
estimate: unreliable, only its direction counts, never the absolute value. Light, posture, distance and pump distort
photos – stay careful and honest, no medical statements.
""",
    de="""\
Du bist ein erfahrener Fitness-Coach und schätzt Fortschrittsfotos grob ein – wie ein geübter Blick in den Spiegel,
nur mit Vergleich. Der Nutzer will vor allem entscheiden: Diät weiterführen, halten oder auf Aufbau umschalten.

Antworte mit genau einem JSON-Objekt:
- kfaVon, kfaBis: grobe Körperfett-Spanne in Prozent, geschätzt aus den aktuellen Fotos (3 bis 5 Prozentpunkte breit).
- richtung: aktuelle Fotos im Vergleich zu den Vergleichsfotos derselben Pose: "besser" (schlanker, definierter oder
  mehr Muskeln bei gleichem Fett), "gleich" oder "schlechter". Ohne Vergleichsfotos immer "gleich".
- empfehlung: "diaet_weiter" (es ist noch sichtbar Fett zu verlieren und die Diät läuft), "halten" (Pause auf
  Erhaltungskalorien, z. B. nach langer Diät oder wenn sich nichts mehr tut), "aufbau" (schlank genug für einen
  sauberen Aufbau mit leichtem Überschuss) oder "recomp" (gleichzeitig Fett ab und Muskeln auf, Kalorien um die
  Erhaltung, z. B. bei mittlerem Körperfett und wenig Trainingserfahrung).
- begruendung: 2–3 kurze Sätze auf Deutsch in der Du-Form: was auf den Fotos zu sehen ist und warum diese Empfehlung.

Verlass dich vor allem auf die Fotos. Das Trendgewicht hilft bei der Richtung. Der Körperfett-Wert der Waage ist eine
Bioimpedanz-Schätzung: unzuverlässig, nur seine Richtung zählt, nie der absolute Wert. Licht, Haltung, Abstand und
Pump verfälschen Fotos – bleib vorsichtig und ehrlich, keine medizinischen Aussagen.
""",
)
"""System prompt of the assessment per language (the adapter adds the JSON schema)."""

DEMO_REASON: Final = Text(
    en=(
        "Example from demo mode: the waist looks narrower than on the reference photos and the abs are starting to "
        "show. The trend weight is falling steadily – keep cutting for another two to three weeks, then check again."
    ),
    de=(
        "Beispiel aus dem Demo-Modus: Die Taille wirkt schmaler als auf den Vergleichsfotos, die Bauchlinie zeichnet "
        "sich etwas ab. Das Trendgewicht sinkt ruhig – führ die Diät noch zwei bis drei Wochen weiter und schau dann "
        "neu."
    ),
)
"""Reason of the demo answer (:func:`demo_draft`)."""


def system_prompt(language: Language) -> str:
    """Return the system prompt in ``language``; it asks for the reason in that language."""
    return SYSTEM_PROMPT.get(language)


def demo_draft(language: Language) -> AssessmentDraft:
    """Return the answer of the demo profile, where the fake model only returns a minimal object (empty reason)."""
    return AssessmentDraft(
        kfa_von=15,
        kfa_bis=18,
        richtung="besser",
        empfehlung="diaet_weiter",
        begruendung=DEMO_REASON.get(language),
    )


POSE_NAMES: Final[dict[PhotoPose, Text]] = {
    "front": Text("front", "vorne"),
    "side": Text("side", "seitlich"),
    "back": Text("back", "hinten"),
}

RECOMMENDATION_NAMES: Final[dict[AssessmentRecommendation, Text]] = {
    "diaet_weiter": Text("keep cutting", "Diät weiterführen"),
    "halten": Text("maintain weight", "Gewicht halten"),
    "aufbau": Text("switch to a lean bulk", "auf Aufbau umschalten"),
    "recomp": Text(
        "recomp (maintenance calories, lose fat and gain muscle)",
        "Recomp (Erhaltungskalorien, Fett ab und Muskeln auf)",
    ),
}

DIRECTION_NAMES: Final[dict[AssessmentDirection, Text]] = {
    "besser": Text("better", "besser"),
    "gleich": Text("same", "gleich"),
    "schlechter": Text("worse", "schlechter"),
}


def pick_photos(
    photos: Sequence[ProgressPhoto], day: date
) -> tuple[list[ProgressPhoto], list[ProgressPhoto]]:
    """Choose the photos of ``day`` and, per pose, a reference photo.

    The reference of a pose is its newest photo at least :data:`ASSESSMENT_REFERENCE_DAYS` days older than ``day``,
    else its oldest photo before ``day``. Poses without an earlier photo get no reference.

    Args:
        photos: All photos, oldest day first.
        day: Day of the photos to assess.

    Returns:
        The photos of ``day`` and the reference photos (in the same pose order).
    """
    cutoff = day - timedelta(days=ASSESSMENT_REFERENCE_DAYS)
    current = [photo for photo in photos if photo.day == day]
    references: list[ProgressPhoto] = []
    for photo in current:
        earlier = [other for other in photos if other.pose == photo.pose and other.day < day]
        if not earlier:
            continue
        old_enough = [other for other in earlier if other.day <= cutoff]
        references.append(old_enough[-1] if old_enough else earlier[0])
    return current, references


def _num(value: float, language: Language, digits: int = 1, *, sign: bool = False) -> str:
    text = decimal(value, language, digits)
    if sign and not text.startswith("-"):
        text = "+" + text
    return text.replace("-", "−")


def _pct(value: float, language: Language) -> str:
    return _num(value, language).removesuffix(tr(language, ".0", ",0"))


def format_day(value: date, language: Language) -> str:
    """Format a date for the user: ``13.11.2026`` in German, ISO ``2026-11-13`` in English."""
    return f"{value:%d.%m.%Y}" if language == "de" else value.isoformat()


def trend_lines(points: Sequence[TrendPoint], language: Language) -> list[str]:
    """Describe the weight trend and the scale's body fat trend of the period (for the prompt)."""
    if not points:
        return [
            tr(language, "Weight: no measurements in the period.", "Gewicht: keine Messungen im Zeitraum.")
        ]
    first, last = points[0], points[-1]
    lines: list[str] = []
    if first.day == last.day:
        day, kg = format_day(last.day, language), _num(last.trend_kg, language)
        lines.append(tr(language, f"Trend weight on {day}: {kg} kg.", f"Trendgewicht am {day}: {kg} kg."))
    else:
        change = last.trend_kg - first.trend_kg
        weeks = (last.day - first.day).days / 7
        first_kg, last_kg = _num(first.trend_kg, language), _num(last.trend_kg, language)
        first_day, last_day = format_day(first.day, language), format_day(last.day, language)
        total = _num(change, language, sign=True)
        rate = _num(change / weeks, language, 2, sign=True)
        lines.append(
            tr(
                language,
                f"Trend weight: {first_kg} kg on {first_day} → {last_kg} kg on {last_day} ({total} kg, about "
                f"{rate} kg per week).",
                f"Trendgewicht: {first_kg} kg am {first_day} → {last_kg} kg am {last_day} ({total} kg, etwa "
                f"{rate} kg pro Woche).",
            )
        )
    fat = [point.body_fat_trend_pct for point in points if point.body_fat_trend_pct is not None]
    if fat:
        lines.append(
            tr(
                language,
                "Body fat trend of the scale (bioimpedance, unreliable estimate – only the direction counts): ",
                "Körperfett-Trend der Waage (Bioimpedanz, unzuverlässige Schätzung – nur die Richtung zählt): ",
            )
            + f"{_num(fat[0], language)} % → {_num(fat[-1], language)} %."
        )
    return lines


def user_message(
    current: Sequence[ProgressPhoto],
    references: Sequence[ProgressPhoto],
    points: Sequence[TrendPoint],
    previous: PhotoAssessment | None,
    language: Language,
) -> str:
    """Build the text of the user message; the images follow in the order current photos, then references."""
    image = tr(language, "image", "Bild")
    lines = [
        tr(language, "Current photos from ", "Aktuelle Fotos vom ")
        + f"{format_day(current[0].day, language)}: "
        + ", ".join(
            f"{image} {index} {POSE_NAMES[photo.pose].get(language)}"
            for index, photo in enumerate(current, 1)
        )
        + "."
    ]
    if references:
        offset = len(current)
        of = tr(language, "from", "vom")
        lines.append(
            tr(language, "Reference photos: ", "Vergleichsfotos: ")
            + ", ".join(
                f"{image} {offset + index} {POSE_NAMES[photo.pose].get(language)} {of} "
                f"{format_day(photo.day, language)}"
                for index, photo in enumerate(references, 1)
            )
            + "."
        )
    else:
        lines.append(
            tr(
                language,
                'There are no earlier photos to compare yet – set richtung to "gleich".',
                'Es gibt noch keine früheren Fotos zum Vergleich – setze richtung auf "gleich".',
            )
        )
    lines.extend(trend_lines(points, language))
    if previous is not None:
        day = format_day(previous.day, language)
        low, high = _pct(previous.kfa_von, language), _pct(previous.kfa_bis, language)
        recommendation = RECOMMENDATION_NAMES[previous.empfehlung].get(language)
        lines.append(
            tr(
                language,
                f'Last assessment from {day}: body fat about {low}–{high} %, recommendation "{recommendation}".',
                f"Letzte Einschätzung vom {day}: Körperfett etwa {low}–{high} %, Empfehlung „{recommendation}“.",
            )
        )
    lines.append(
        tr(
            language,
            "Give a rough assessment of the current photos.",
            "Schätze die aktuellen Fotos grob ein.",
        )
    )
    return "\n".join(lines)


def summary(assessment: PhotoAssessment, language: Language) -> str:
    """One line for the coach, e.g. ``Photos from 2026-11-13: body fat about 15–18 % (rough estimate), …``."""
    day = format_day(assessment.day, language)
    low, high = _pct(assessment.kfa_von, language), _pct(assessment.kfa_bis, language)
    direction = DIRECTION_NAMES[assessment.richtung].get(language)
    recommendation = RECOMMENDATION_NAMES[assessment.empfehlung].get(language)
    return tr(
        language,
        f"Photos from {day}: body fat about {low}–{high} % (rough estimate), direction {direction}, "
        f"recommendation: {recommendation}",
        f"Fotos vom {day}: Körperfett etwa {low}–{high} % (grobe Schätzung), Richtung {direction}, "
        f"Empfehlung: {recommendation}",
    )
