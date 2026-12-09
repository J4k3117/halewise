# SPDX-License-Identifier: AGPL-3.0-only

"""Texts of the demo's photo assessments and weekly reviews in English and German (built from the real numbers).

The seed's scripted model answers with these drafts; the coach and the body module then render them like any
model answer (headings, number lines and labels come from their own translations).
"""

import random
from datetime import date
from typing import Final

from halewise.core.i18n import Language, Text, decimal, tr
from halewise.modules.body.assessment import AssessmentDraft
from halewise.modules.coach.reviews import ReviewDraft
from halewise.modules.insights.ports import WeekReview

MONTHS: Final = (
    Text("Jan", "Jan."),
    Text("Feb", "Feb."),
    Text("Mar", "März"),
    Text("Apr", "Apr."),
    Text("May", "Mai"),
    Text("Jun", "Juni"),
    Text("Jul", "Juli"),
    Text("Aug", "Aug."),
    Text("Sep", "Sep."),
    Text("Oct", "Okt."),
    Text("Nov", "Nov."),
    Text("Dec", "Dez."),
)


def short_date(day: date, language: Language) -> str:
    """``Jun 12`` / ``12. Juni`` (independent of the system locale)."""
    month = MONTHS[day.month - 1].get(language)
    return tr(language, f"{month} {day.day}", f"{day.day}. {month}")


def assessment(
    body_fat: float,
    fat: float,
    change_kg: float,
    reference: date | None,
    language: Language,
    rng: random.Random,
) -> AssessmentDraft:
    """Return the coach's assessment of a photo round.

    Args:
        body_fat: Body fat trend of the scale on the photo day.
        fat: Body look of the silhouette (1 = start of the cut, 0 = lean).
        change_kg: Change of the trend weight since the reference photos.
        reference: Day of the reference photos (``None`` for the first round).
        language: Language of the reason.
        rng: Random source for the width of the range.
    """
    centre = round((body_fat - 2.0) * 2) / 2
    width = rng.choice((3.0, 4.0))
    low, high = centre - width / 2, centre + width / 2

    def draft(direction: str, reason: Text) -> AssessmentDraft:
        return AssessmentDraft.model_validate(
            {
                "kfa_von": low,
                "kfa_bis": high,
                "richtung": direction,
                "empfehlung": "diaet_weiter",
                "begruendung": reason.get(language),
            }
        )

    if reference is None:
        return draft(
            "gleich",
            Text(
                "These are the first photos, so there is nothing to compare yet. There is visible fat around the "
                "belly and the hips; a steady cut with high protein is a good plan.",
                "Das sind die ersten Fotos, es gibt also noch keinen Vergleich. Am Bauch und an den Hüften ist "
                "sichtbar Fett; eine ruhige Diät mit viel Protein ist ein guter Plan.",
            ),
        )
    en_since, de_since = short_date(reference, "en"), short_date(reference, "de")
    if change_kg > -0.4:
        return draft(
            "gleich",
            Text(
                f"The photos look very similar to the ones from {en_since}; light and posture make small changes "
                "hard to see. The trend weight has barely moved, which fits. Stay the course for two more weeks "
                "before changing anything.",
                f"Die Fotos sehen denen vom {de_since} sehr ähnlich; Licht und Haltung machen kleine Änderungen "
                "schwer sichtbar. Das Trendgewicht hat sich kaum bewegt, das passt dazu. Bleib noch zwei Wochen "
                "dabei, bevor du etwas änderst.",
            ),
        )
    if fat > 0.6:
        reason = Text(
            f"Compared with the photos from {en_since}, the waist looks a little narrower and the face slightly "
            "leaner. There is still clearly visible fat around the belly and hips, so the cut has room to go. "
            "Keep the deficit and the training as they are.",
            f"Verglichen mit den Fotos vom {de_since} wirkt die Taille etwas schmaler und das Gesicht etwas "
            "schlanker. Am Bauch und an den Hüften ist noch deutlich Fett zu sehen, die Diät hat also Luft. "
            "Lass Defizit und Training, wie sie sind.",
        )
    elif fat > 0.25:
        reason = Text(
            f"The waistline has tightened noticeably since {en_since}, and the side view shows a flatter "
            f"stomach. The trend weight is down {decimal(abs(change_kg), 'en')} kg at a healthy pace. Continue "
            "the cut and keep protein high to hold on to muscle.",
            f"Die Taille ist seit dem {de_since} deutlich schmaler, und von der Seite ist der Bauch flacher. Das "
            f"Trendgewicht ist {decimal(abs(change_kg), 'de')} kg gesunken, in einem gesunden Tempo. Führ die "
            "Diät weiter und halte das Protein hoch, damit die Muskeln bleiben.",
        )
    else:
        reason = Text(
            f"The midsection is visibly leaner than on {en_since}, and the shoulders and arms stand out more. "
            "You are getting close to a good stopping point: keep going for three to four more weeks, then plan "
            "a few weeks at maintenance.",
            f"Die Körpermitte ist sichtbar schlanker als am {de_since}, Schultern und Arme treten stärker "
            "hervor. Ein guter Endpunkt ist nah: noch drei bis vier Wochen weiter, dann ein paar Wochen auf "
            "Erhaltungskalorien.",
        )
    return draft("besser", reason)


GENERIC_POINTS: Final = (
    Text(
        "Keep the weekend calories close to the weekday target.",
        "Halte die Kalorien am Wochenende nah am Ziel der Werktage.",
    ),
    Text(
        "Weigh in every morning after the bathroom and before breakfast.",
        "Wieg dich jeden Morgen nach dem Bad und vor dem Frühstück.",
    ),
    Text("Take a 20-minute walk on your rest days.", "Geh an trainingsfreien Tagen 20 Minuten spazieren."),
    Text("Prepare two lunches ahead on Sunday evening.", "Bereite am Sonntagabend zwei Mittagessen vor."),
    Text(
        "Go to bed 30 minutes earlier on training days.",
        "Geh an Trainingstagen 30 Minuten früher ins Bett.",
    ),
)


def review(numbers: WeekReview, language: Language, rng: random.Random) -> ReviewDraft:
    """Return the coach's weekly review for the numbers of one week."""
    lang = language
    training, nutrition, weight = numbers.training, numbers.nutrition, numbers.weight
    workouts = training.workouts if training else 0
    planned = training.planned if training and training.planned else 4
    records = len(training.records) if training else 0
    change = weight.change_kg if weight else None

    if change is not None and change <= -0.15:
        summary = tr(
            lang,
            f"Good week: the trend weight dropped by {decimal(abs(change), lang)} kg and you trained {workouts} "
            "times.",
            f"Gute Woche: Das Trendgewicht ist um {decimal(abs(change), lang)} kg gesunken, und du hast "
            f"{workouts}-mal trainiert.",
        )
    elif change is not None and change >= 0.15:
        summary = tr(
            lang,
            f"The trend weight went up by {decimal(change, lang)} kg - most likely water. Stay calm and keep the "
            "routine.",
            f"Das Trendgewicht ist um {decimal(change, lang)} kg gestiegen - wahrscheinlich Wasser. Bleib ruhig "
            "und bei deiner Routine.",
        )
    else:
        summary = tr(
            lang,
            f"A steady week with {workouts} workouts; the trend weight held almost still.",
            f"Eine ruhige Woche mit {workouts} Einheiten; das Trendgewicht blieb fast gleich.",
        )

    training_text = tr(
        lang,
        f"You finished {workouts} of {planned} planned sessions.",
        f"Du hast {workouts} von {planned} geplanten Einheiten geschafft.",
    )
    if records:
        training_text += tr(
            lang,
            f" {records} new personal records - the double progression is paying off.",
            f" {records} neue Bestwerte - die doppelte Progression zahlt sich aus.",
        )
    else:
        training_text += tr(
            lang,
            " No new records this week, but the working weights held up well in a deficit.",
            " Diese Woche keine neuen Bestwerte, aber die Arbeitsgewichte haben im Defizit gut gehalten.",
        )

    nutrition_text = ""
    points: list[Text] = []
    if nutrition is not None and nutrition.days_logged:
        kcal, target = f"{nutrition.avg_kcal or 0:.0f}", f"{nutrition.budget.kcal:.0f}"
        nutrition_text = tr(
            lang,
            f"You logged {nutrition.days_logged} of {numbers.days_elapsed} days and averaged {kcal} kcal against "
            f"a target of {target} kcal. The protein target was reached on {nutrition.protein_goal_days} days.",
            f"Du hast an {nutrition.days_logged} von {numbers.days_elapsed} Tagen eingetragen, im Schnitt {kcal} "
            f"kcal bei einem Ziel von {target} kcal. Das Protein-Ziel hast du an {nutrition.protein_goal_days} "
            "Tagen erreicht.",
        )
        if nutrition.days_logged < numbers.days_elapsed:
            points.append(
                Text(
                    "Log every day, including the weekend - a rough estimate is better than a gap.",
                    "Trag jeden Tag ein, auch am Wochenende - eine grobe Schätzung ist besser als eine Lücke.",
                )
            )
        if nutrition.protein_goal_days < nutrition.days_logged:
            points.append(
                Text(
                    "Start the day with a protein-rich breakfast to hit the protein target more often.",
                    "Starte mit einem eiweißreichen Frühstück, dann erreichst du das Protein-Ziel öfter.",
                )
            )
    if workouts < planned:
        points.append(
            Text(
                "Block your training days in the calendar for next week.",
                "Trag deine Trainingstage für nächste Woche fest in den Kalender ein.",
            )
        )

    body_text = ""
    if (
        weight is not None
        and weight.start_kg is not None
        and weight.end_kg is not None
        and change is not None
    ):
        start, end, delta = (
            decimal(weight.start_kg, lang),
            decimal(weight.end_kg, lang),
            decimal(change, lang),
        )
        sign = "+" if change > 0 else ""
        body_text = tr(
            lang,
            f"The trend weight went from {start} to {end} kg ({sign}{delta} kg) over {weight.measurements} "
            "weigh-ins.",
            f"Das Trendgewicht ging bei {weight.measurements} Messungen von {start} auf {end} kg "
            f"({sign}{delta} kg).",
        )
        fat = numbers.body_fat
        if fat is not None and fat.change_pct is not None:
            points_text = decimal(abs(fat.change_pct), lang)
            body_text += tr(
                lang,
                f" The scale's body fat moved {'down' if fat.change_pct < 0 else 'up'} by {points_text} points - "
                "only the direction counts.",
                f" Der Körperfettwert der Waage ging um {points_text} Punkte "
                f"{'runter' if fat.change_pct < 0 else 'hoch'} - nur die Richtung zählt.",
            )
    extra = [point for point in GENERIC_POINTS if point not in points]
    rng.shuffle(extra)
    chosen = [point.get(lang) for point in (points + extra)[:3]]
    return ReviewDraft(
        fazit=summary, training=training_text, ernaehrung=nutrition_text, koerper=body_text, punkte=chosen
    )
