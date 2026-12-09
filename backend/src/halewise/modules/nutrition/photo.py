# SPDX-License-Identifier: AGPL-3.0-only

"""Implementation of :class:`halewise.modules.nutrition.ports.MealPhotoService`: estimate a dish from a photo.

The language model (role ``coach``, it must understand images) answers with one JSON object per call
(:meth:`~halewise.modules.llm.ports.LLM.complete_json`): the dish, its components with grams, kcal and macros and
how sure it is. Components are then matched to stored foods (local food search only, so the estimate stays fast and
works offline); a match replaces the estimated nutrients by the database values for the estimated grams.

Prompts and fixed texts exist in English and German; the model is asked to write its names and notes in the
user's language (resolved from the scope, then passed to the pure prompt functions).

The ``demo`` profile uses the fake model, which answers with a minimal (empty) object. Then a fixed example in the
user's language is returned instead (:func:`demo_estimate`), so the review screen can be tried without a model.
"""

import re
from collections.abc import Mapping, Sequence
from typing import Any, Final

from halewise.core.errors import UnavailableError, ValidationFailedError
from halewise.core.i18n import Language, Text, tr
from halewise.core.media import decode_data_url
from halewise.core.runtime import Scope
from halewise.modules.foods.ports import (
    MACROS,
    Food,
    FoodService,
    NutrientValues,
    add_nutrients,
    complete_nutrients,
    scale_nutrients,
)
from halewise.modules.llm.ports import LLM, ChatMessage, EndpointKind, LLMInvalidOutput
from halewise.modules.nutrition.ports import (
    MAX_AMOUNT_G,
    MAX_COMPONENTS,
    ComponentEstimateIn,
    Confidence,
    PhotoComponent,
    PhotoComponentIn,
    PhotoEstimate,
    PhotoEstimateIn,
    PhotoRefineIn,
)

ESTIMATE_FAILED: Final = "estimate_failed"
"""Error code when the model gave no usable estimate (even after its retry)."""

_COMPONENT_SCHEMA: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "name": {
            "type": "string",
            "minLength": 1,
            "maxLength": 200,
            "description": "name in the user's language",
        },
        "grams": {"type": "number", "exclusiveMinimum": 0, "maximum": MAX_AMOUNT_G},
        "kcal": {"type": "number", "minimum": 0, "description": "kcal of these grams"},
        "protein": {"type": "number", "minimum": 0, "description": "grams of protein in these grams"},
        "fat": {"type": "number", "minimum": 0},
        "carbs": {"type": "number", "minimum": 0, "description": "available carbohydrates without fibre"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
    "required": ["name", "grams", "kcal", "protein", "fat", "carbs", "confidence"],
}

ESTIMATE_SCHEMA: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        "dish": {
            "type": "string",
            "maxLength": 200,
            "description": "name of the dish in the user's language",
        },
        "components": {"type": "array", "items": _COMPONENT_SCHEMA, "maxItems": MAX_COMPONENTS},
        "note": {
            "type": "string",
            "maxLength": 500,
            "description": "short remark in the user's language, optional",
        },
    },
    "required": ["dish", "components"],
}
"""JSON schema of the model's answer for :meth:`MealPhotoServiceImpl.estimate` and ``refine``."""

COMPONENT_SCHEMA: Final[dict[str, Any]] = _COMPONENT_SCHEMA
"""JSON schema of the model's answer for :meth:`MealPhotoServiceImpl.estimate_component`."""

SYSTEM_ESTIMATE: Final = Text(
    en="""\
You estimate meals in photos for a food diary.
- Recognize the dish and split it into its visible components (e.g. base, cream, fruit, sauce, side dish).
- For each component estimate the amount in grams (the portion eaten in the photo) and its kcal, protein, fat and \
carbohydrates (available ones, without fibre). Use plates, cutlery and hands to judge the size.
- confidence: "high" if component and amount are clear, "medium" for the usual uncertainty, "low" if you have to \
guess (e.g. hidden ingredients like oil, an unclear cream).
- Names in English, short and generic (e.g. "buttercream", "rice, cooked"), so they can be found in a food \
database.
- A hint from the person takes precedence over what you see.
- If you see no food, return an empty list components and explain why in a short English note.
""",
    de="""\
Du schätzt Mahlzeiten auf Fotos für ein Ernährungstagebuch.
- Erkenne das Gericht und zerlege es in seine sichtbaren Bestandteile (z. B. Boden, Creme, Obst, Soße, Beilage).
- Schätze für jeden Bestandteil die Menge in Gramm (die gegessene Portion auf dem Foto) und dafür kcal, Protein, \
Fett und Kohlenhydrate (verwertbare, ohne Ballaststoffe). Nutze Teller, Besteck und Hände als Größenvergleich.
- confidence: "high", wenn Bestandteil und Menge klar sind, "medium" bei üblicher Unsicherheit, "low", wenn du raten \
musst (z. B. versteckte Zutaten wie Öl, unklare Creme).
- Namen auf Deutsch, kurz und allgemein (z. B. "Buttercreme", "Reis gekocht"), so dass man sie in einer \
Lebensmitteldatenbank findet.
- Ein Hinweis der Person geht vor dem, was du siehst.
- Siehst du kein Essen, gib eine leere Liste components zurück und erkläre es kurz in note.
""",
)
"""System prompt of :meth:`MealPhotoServiceImpl.estimate` (texts of the model in the user's language)."""

SYSTEM_REFINE: Final = Text(
    en="""\
You correct an estimate of a meal for a food diary.
- You get the current components (name, grams, nutrients) and a hint from the person, sometimes also the photo.
- Return the complete, updated list. Components the hint does not concern stay unchanged, with the same name and \
the same grams.
- If the hint replaces or adds something (e.g. "The cream is buttercream"), estimate grams, kcal, protein, fat and \
carbohydrates for it again.
- confidence as for a new estimate ("high", "medium", "low"). Names in English, short and generic.
""",
    de="""\
Du korrigierst eine Schätzung einer Mahlzeit für ein Ernährungstagebuch.
- Du bekommst die aktuellen Bestandteile (Name, Gramm, Nährwerte) und einen Hinweis der Person, manchmal auch das \
Foto.
- Gib die vollständige, aktualisierte Liste zurück. Bestandteile, die der Hinweis nicht betrifft, übernimmst du \
mit gleichem Namen und gleichen Gramm unverändert.
- Ersetzt oder ergänzt der Hinweis etwas (z. B. "Die Creme ist Buttercreme"), schätze dafür Gramm, kcal, Protein, \
Fett und Kohlenhydrate neu.
- confidence wie bei einer neuen Schätzung ("high", "medium", "low"). Namen auf Deutsch, kurz und allgemein.
""",
)
"""System prompt of :meth:`MealPhotoServiceImpl.refine`."""

SYSTEM_COMPONENT: Final = Text(
    en="""\
You estimate the nutrients of a single ingredient for a food diary.
- The person describes the ingredient in words (e.g. "1 tbsp olive oil", "a handful of nuts").
- If the amount is given in grams, take exactly that. Otherwise estimate a usual amount.
- Give kcal, protein, fat and carbohydrates (available ones) for these grams, plus confidence.
- name: short English name without the amount (e.g. "olive oil").
""",
    de="""\
Du schätzt die Nährwerte einer einzelnen Zutat für ein Ernährungstagebuch.
- Die Person beschreibt die Zutat in Worten (z. B. "1 EL Olivenöl", "eine Handvoll Nüsse").
- Ist die Menge in Gramm angegeben, nimm genau diese. Sonst schätze eine übliche Menge.
- Gib kcal, Protein, Fett und Kohlenhydrate (verwertbare) für diese Gramm an, dazu confidence.
- name: kurzer deutscher Name ohne Mengenangabe (z. B. "Olivenöl").
""",
)
"""System prompt of :meth:`MealPhotoServiceImpl.estimate_component`."""

DEMO_NAME: Final = Text("Slice of strawberry cake", "Stück Erdbeertorte")
DEMO_NOTE: Final = Text(
    "Demo: example estimate without a real language model.",
    "Demo: Beispielschätzung ohne echtes Sprachmodell.",
)
DEMO_COMPONENTS: Final[tuple[tuple[Text, float, float, float, float, float, Confidence], ...]] = (
    # name, grams, kcal, protein, fat, carbs, confidence
    (Text("Sponge base", "Biskuitboden"), 60, 175, 4.5, 3.0, 32.0, "medium"),
    (Text("Cream cheese frosting", "Frischkäsecreme"), 50, 150, 3.0, 13.0, 5.5, "low"),
    (Text("Strawberries", "Erdbeeren"), 40, 13, 0.3, 0.2, 2.2, "high"),
)
"""The demo estimate (a piece of cake whose cream can be swapped for buttercream)."""

FALLBACK_NAME: Final = Text("Meal", "Mahlzeit")
"""Name of an estimate with several components when the model gave no dish name."""

_WORD: Final = re.compile(r"\w+")


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.casefold()))


def is_match(name: str, food: Food) -> bool:
    """Whether ``food`` is a plausible database match for a component called ``name``.

    Every word of ``name`` must be a whole word of the food's name ("Frischkäse" matches "Frischkäse
    Doppelrahmstufe", "Reis" does not match "Reiswaffeln").
    """
    wanted = _words(name)
    return bool(wanted) and wanted <= _words(food.name) and "kcal" in food.nutrients


def _macros(item: Mapping[str, Any]) -> NutrientValues:
    return complete_nutrients({code: float(item.get(code, 0) or 0) for code in MACROS})


def _scaled(nutrients: Mapping[str, float], factor: float) -> NutrientValues:
    return {code: round(value * factor, 3) for code, value in nutrients.items()}


def _grams(value: Any) -> float:
    return round(min(max(float(value), 0.1), MAX_AMOUNT_G), 1)


def _line(component: PhotoComponentIn, language: Language) -> str:
    """One component for the refine prompt: "- Sponge base: 60 g, 175 kcal, P 4.5 g, F 3 g, C 32 g"."""
    name = f"{component.name} ({component.brand})" if component.brand else component.name
    values = component.nutrients
    parts = [f"{component.amount_g:g} g"]
    if "kcal" in values:
        parts.append(f"{values['kcal']:g} kcal")
    carbs = tr(language, "C", "K")
    parts.extend(
        f"{label} {values[code]:g} g"
        for code, label in (("protein", "P"), ("fat", "F"), ("carbs", carbs))
        if code in values
    )
    return f"- {name}: {', '.join(parts)}"


def estimate_prompt(hint: str | None, language: Language) -> str:
    """The user message of an estimate: the request and the person's hint (if any)."""
    text = tr(language, "Estimate this meal.", "Schätze diese Mahlzeit.")
    if hint and hint.strip():
        text += "\n" + tr(language, "Hint from the person: ", "Hinweis der Person: ") + hint.strip()
    return text


def refine_prompt(data: PhotoRefineIn, language: Language) -> str:
    """The user message of a refinement: dish, current components and the person's hint."""
    dish = tr(language, "Dish", "Gericht")
    lines = [
        f"{dish}: {data.name}" if data.name else f"{dish}: " + tr(language, "(no name)", "(ohne Namen)"),
        tr(language, "Components:", "Bestandteile:"),
    ]
    lines.extend(_line(component, language) for component in data.components)
    hint = (data.hint or "").strip()
    lines.append(
        tr(language, "Hint from the person: ", "Hinweis der Person: ") + hint
        if hint
        else tr(
            language,
            "No hint: check the estimate once more.",
            "Kein Hinweis: prüfe die Schätzung noch einmal.",
        )
    )
    return "\n".join(lines)


def component_prompt(data: ComponentEstimateIn, language: Language) -> str:
    """The user message of a single-ingredient estimate: the description and the grams (if given)."""
    text = tr(language, "Ingredient: ", "Zutat: ") + data.text.strip()
    if data.amount_g is not None:
        text += "\n" + tr(language, "Amount: ", "Menge: ") + f"{data.amount_g:g} g"
    return text


def demo_estimate(language: Language, model: str) -> PhotoEstimate:
    """The fixed example the ``demo`` profile shows instead of a real estimate (texts in ``language``)."""
    components = [
        PhotoComponent(
            name=name.get(language),
            amount_g=grams,
            nutrients=complete_nutrients({"kcal": kcal, "protein": protein, "fat": fat, "carbs": carbs}),
            confidence=confidence,
        )
        for name, grams, kcal, protein, fat, carbs, confidence in DEMO_COMPONENTS
    ]
    return PhotoEstimate(
        name=DEMO_NAME.get(language),
        components=components,
        totals=add_nutrients(*(component.nutrients for component in components)),
        note=DEMO_NOTE.get(language),
        model=model,
    )


class MealPhotoServiceImpl:
    """Photo estimates with the ``coach`` model; components matched to stored foods of ``foods``."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    @property
    def _llm(self) -> LLM:
        return self._scope.service(LLM)

    @property
    def _foods(self) -> FoodService:
        return self._scope.service(FoodService)

    async def _ask(
        self, system: Text, text: str, schema: dict[str, Any], image: str | None, language: Language
    ) -> tuple[dict[str, Any], str]:
        """Ask the ``coach`` model; return its answer and its name.

        Raises:
            LLMUnavailable: If no model is usable (passed on, the app explains it).
            UnavailableError: If the model gave no valid answer (code :data:`ESTIMATE_FAILED`).
        """
        model = await self._llm.model("coach")
        message = ChatMessage(role="user", content=text, images=[image] if image else [])
        try:
            answer = await self._llm.complete_json(system.get(language), [message], schema, role="coach")
        except LLMInvalidOutput as exc:
            raise UnavailableError(
                Text(
                    "The AI did not give a usable estimate. Please try again.",
                    "Die KI hat keine brauchbare Schätzung geliefert. Versuch es noch einmal.",
                ),
                code=ESTIMATE_FAILED,
            ) from exc
        return answer, model.name

    @staticmethod
    def _is_fake(model: str) -> bool:
        return model.startswith(f"{EndpointKind.FAKE}:")

    async def _match(self, name: str) -> Food | None:
        """The first stored food (local search, no network) that plausibly is ``name``."""
        try:
            found = await self._foods.search(name, limit=5, online=False)
        except ValidationFailedError:
            return None
        return next((food for food in found if is_match(name, food)), None)

    async def _component(self, item: Mapping[str, Any]) -> PhotoComponent:
        """A component from the model's answer, with database values if a stored food matches."""
        name = str(item["name"]).strip()
        grams = _grams(item["grams"])
        confidence: Confidence = item.get("confidence", "medium")
        food = await self._match(name)
        if food is not None:
            return PhotoComponent(
                name=food.name,
                brand=food.brand,
                amount_g=grams,
                nutrients=scale_nutrients(food.nutrients, grams),
                confidence=confidence,
                food_id=food.id,
            )
        return PhotoComponent(name=name, amount_g=grams, nutrients=_macros(item), confidence=confidence)

    @staticmethod
    def _result(
        name: str, components: Sequence[PhotoComponent], note: Any, model: str, language: Language
    ) -> PhotoEstimate:
        fallback = components[0].name if len(components) == 1 else FALLBACK_NAME.get(language)
        return PhotoEstimate(
            name=name.strip() or fallback,
            components=list(components),
            totals=add_nutrients(*(component.nutrients for component in components)),
            note=(str(note).strip() or None) if note else None,
            model=model,
        )

    # Port ------------------------------------------------------------------------------------------
    async def estimate(self, data: PhotoEstimateIn) -> PhotoEstimate:
        """Recognize the dish and its components; match them to stored foods."""
        decode_data_url(data.image)
        lang = await self._scope.language()
        text = estimate_prompt(data.hint, lang)
        answer, model = await self._ask(SYSTEM_ESTIMATE, text, ESTIMATE_SCHEMA, data.image, lang)
        items = answer.get("components") or []
        if not items and self._is_fake(model):
            return demo_estimate(lang, model)
        if not items:
            note = str(answer.get("note") or "").strip()
            raise ValidationFailedError(
                note
                or Text("No food could be seen in the photo.", "Auf dem Foto war kein Essen zu erkennen.")
            )
        components = [await self._component(item) for item in items]
        return self._result(str(answer.get("dish", "")), components, answer.get("note"), model, lang)

    async def refine(self, data: PhotoRefineIn) -> PhotoEstimate:
        """Estimate again from the current components and a hint; unchanged components keep their values."""
        if data.image is not None:
            decode_data_url(data.image)
        lang = await self._scope.language()
        answer, model = await self._ask(
            SYSTEM_REFINE, refine_prompt(data, lang), ESTIMATE_SCHEMA, data.image, lang
        )
        items = answer.get("components") or []
        if not items and self._is_fake(model):  # demo: keep what the user has
            current = [self._kept(component, component.amount_g) for component in data.components]
            return self._result(data.name or "", current, DEMO_NOTE.get(lang), model, lang)
        if not items:
            raise ValidationFailedError(
                Text(
                    "The AI returned no components. Try another hint.",
                    "Die KI hat keine Bestandteile zurückgegeben. Versuch einen anderen Hinweis.",
                )
            )
        known = {component.name.casefold().strip(): component for component in data.components}
        components: list[PhotoComponent] = []
        for item in items:
            previous = known.get(str(item["name"]).casefold().strip())
            if previous is not None and "kcal" in previous.nutrients:
                components.append(self._kept(previous, _grams(item["grams"]), item.get("confidence")))
            else:
                components.append(await self._component(item))
        dish = str(answer.get("dish") or data.name or "")
        return self._result(dish, components, answer.get("note"), model, lang)

    @staticmethod
    def _kept(component: PhotoComponentIn, grams: float, confidence: Any = None) -> PhotoComponent:
        """A component the model kept: same food and values, scaled to its (possibly new) grams."""
        factor = grams / component.amount_g
        return PhotoComponent(
            name=component.name,
            brand=component.brand,
            amount_g=grams,
            nutrients=_scaled(complete_nutrients(component.nutrients), factor),
            confidence=confidence if confidence in ("high", "medium", "low") else "medium",
            food_id=component.food_id,
        )

    async def estimate_component(self, data: ComponentEstimateIn) -> PhotoComponent:
        """Estimate one ingredient from free text (grams as given, else estimated)."""
        lang = await self._scope.language()
        answer, model = await self._ask(
            SYSTEM_COMPONENT, component_prompt(data, lang), COMPONENT_SCHEMA, None, lang
        )
        if self._is_fake(model) and not answer.get("kcal"):  # demo: a plausible fixed estimate
            answer = {
                "name": data.text,
                "grams": data.amount_g or 100,
                "kcal": 150,
                "protein": 5,
                "fat": 6,
                "carbs": 18,
                "confidence": "low",
            }
        grams = _grams(answer["grams"])
        nutrients = _macros(answer)
        if data.amount_g is not None and abs(grams - data.amount_g) > 0.05:
            nutrients = _scaled(nutrients, data.amount_g / grams)
            grams = round(data.amount_g, 1)
        name = str(answer.get("name") or "").strip() or data.text.strip()
        return PhotoComponent(
            name=name, amount_g=grams, nutrients=nutrients, confidence=answer.get("confidence", "medium")
        )
