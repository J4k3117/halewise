# SPDX-License-Identifier: AGPL-3.0-only

"""Fictitious catalog of the demo: foods, meal templates, exercises and the training plan (English and German).

Nutrient values are rounded, plausible values per 100 g of common foods; they are not taken from any product.
"""

from dataclasses import dataclass, field
from typing import Final

from halewise.core.i18n import Language, Text, tr


@dataclass(frozen=True, slots=True)
class DemoFood:
    """A custom food: values per 100 g and an optional serving (logged in servings when ``count`` is set)."""

    name: str
    kcal: float
    protein: float
    fat: float
    carbs: float
    sugar: float = 0.0
    fiber: float = 0.0
    salt: float = 0.0
    saturated_fat: float | None = None
    serving: tuple[str, float] | None = None
    """``(label, grams)``."""
    count: bool = False
    """Logged as a number of servings (eggs, bananas, bars) instead of grams."""

    def nutrients(self) -> dict[str, float]:
        """Nutrients per 100 g in the vocabulary of ``foods``."""
        values = {
            "kcal": self.kcal,
            "protein": self.protein,
            "fat": self.fat,
            "carbs": self.carbs,
            "sugar": self.sugar,
            "fiber": self.fiber,
            "salt": self.salt,
        }
        if self.saturated_fat is not None:
            values["saturated_fat"] = self.saturated_fat
        return values


FOODS: Final[dict[str, DemoFood]] = {
    # Breakfast
    "oats": DemoFood("Rolled oats", 372, 13.5, 7.0, 58.7, 1.2, 10.0, 0.02, 1.3),
    "milk": DemoFood("Semi-skimmed milk 1.5%", 47, 3.4, 1.5, 4.8, 4.8, 0, 0.1, 1.0, ("1 glass", 250)),
    "greek_yogurt": DemoFood("Greek yogurt 2%", 73, 9.9, 2.0, 3.9, 3.9, 0, 0.1, 1.3, ("1 pot", 170)),
    "skyr": DemoFood("Skyr, plain", 63, 11.0, 0.2, 4.0, 4.0, 0, 0.1, 0.1, ("1 pot", 450)),
    "blueberries": DemoFood("Blueberries", 57, 0.7, 0.3, 12.1, 10.0, 2.4, 0, None, ("1 handful", 75)),
    "banana": DemoFood("Banana", 89, 1.1, 0.3, 20.2, 12.2, 2.6, 0, None, ("1 medium", 120), count=True),
    "whey": DemoFood("Whey protein, vanilla", 380, 76.0, 6.0, 7.0, 5.0, 0.5, 0.4, 3.5, ("1 scoop", 30)),
    "eggs": DemoFood("Eggs, large", 143, 12.6, 9.5, 0.7, 0.4, 0, 0.36, 3.1, ("1 egg", 60), count=True),
    "bread": DemoFood(
        "Wholegrain bread", 232, 9.0, 3.0, 39.0, 4.0, 7.5, 1.1, 0.5, ("1 slice", 45), count=True
    ),
    "peanut_butter": DemoFood("Peanut butter, smooth", 600, 25.0, 49.0, 12.0, 6.0, 7.0, 0.02, 9.0),
    "honey": DemoFood("Honey", 304, 0.3, 0, 82.0, 82.0, 0.2, 0.01, 0, ("1 tsp", 7)),
    "granola": DemoFood("Crunchy granola", 448, 9.8, 15.0, 63.0, 19.0, 7.5, 0.3, 4.0),
    "avocado": DemoFood("Avocado", 160, 2.0, 14.7, 1.8, 0.7, 6.7, 0.02, 2.1),
    # Lunch and dinner
    "chicken": DemoFood("Chicken breast, raw", 110, 23.1, 1.4, 0, 0, 0, 0.15, 0.4),
    "rice": DemoFood("Basmati rice, cooked", 130, 2.7, 0.3, 28.0, 0.1, 0.4, 0, 0.1),
    "pasta": DemoFood("Wholewheat pasta, cooked", 149, 5.8, 1.0, 28.0, 0.8, 4.2, 0, 0.2),
    "potatoes": DemoFood("Potatoes, boiled", 77, 2.0, 0.1, 15.6, 0.8, 1.8, 0.02, 0),
    "sweet_potato": DemoFood("Sweet potato, baked", 90, 2.0, 0.2, 18.0, 6.5, 3.3, 0.09, 0),
    "salmon": DemoFood("Salmon fillet", 208, 20.4, 13.4, 0, 0, 0, 0.15, 3.1),
    "beef": DemoFood("Lean ground beef 5%", 137, 21.4, 5.0, 0, 0, 0, 0.17, 2.2),
    "tuna": DemoFood("Tuna in spring water", 112, 25.5, 1.0, 0, 0, 0, 0.9, 0.3, ("1 can", 120)),
    "broccoli": DemoFood("Broccoli", 34, 2.8, 0.4, 4.4, 1.7, 2.6, 0.08, 0.1),
    "salad": DemoFood("Mixed salad greens", 18, 1.3, 0.2, 2.2, 1.5, 1.6, 0.05, 0),
    "olive_oil": DemoFood("Olive oil", 884, 0, 100.0, 0, 0, 0, 0, 14.0, ("1 tbsp", 10)),
    "tomato_sauce": DemoFood("Tomato pasta sauce", 48, 1.6, 1.2, 7.0, 5.8, 1.5, 0.9, 0.2),
    "cheddar": DemoFood("Mature cheddar", 410, 25.0, 34.0, 0.1, 0.1, 0, 1.8, 21.0),
    "wrap": DemoFood(
        "Wholewheat tortilla wrap", 298, 9.0, 7.5, 46.0, 2.5, 6.0, 1.1, 2.5, ("1 wrap", 62), count=True
    ),
    "hummus": DemoFood("Hummus", 166, 7.9, 9.6, 11.0, 0.5, 6.0, 1.0, 1.4),
    "kidney_beans": DemoFood("Kidney beans, canned", 100, 6.9, 0.5, 13.5, 1.8, 6.4, 0.5, 0.1),
    "pizza": DemoFood(
        "Frozen pizza margherita", 245, 10.0, 9.0, 30.0, 3.5, 2.0, 1.2, 4.5, ("1 pizza", 350), count=True
    ),
    "cottage_cheese": DemoFood("Cottage cheese", 98, 11.1, 4.3, 3.4, 2.7, 0, 0.8, 1.7),
    # Snacks
    "apple": DemoFood("Apple", 52, 0.3, 0.2, 11.4, 10.4, 2.4, 0, None, ("1 medium", 180), count=True),
    "protein_bar": DemoFood(
        "Protein bar, chocolate", 352, 33.0, 11.0, 30.0, 4.0, 13.0, 0.5, 5.0, ("1 bar", 60), count=True
    ),
    "almonds": DemoFood("Almonds", 612, 21.2, 52.5, 7.5, 4.4, 12.5, 0, 4.0),
    "dark_chocolate": DemoFood(
        "Dark chocolate 70%", 578, 8.0, 42.0, 33.0, 28.0, 11.0, 0.02, 25.0, ("1 row", 20)
    ),
    "rice_cakes": DemoFood("Rice cakes", 387, 8.0, 2.8, 80.0, 0.6, 4.0, 0.02, 0.6, ("1 cake", 9), count=True),
}
"""Custom foods of the demo by key."""


FOOD_NAMES_DE: Final[dict[str, str]] = {
    "oats": "Haferflocken",
    "milk": "Fettarme Milch 1,5 %",
    "greek_yogurt": "Griechischer Joghurt 2 %",
    "skyr": "Skyr natur",
    "blueberries": "Heidelbeeren",
    "banana": "Banane",
    "whey": "Whey-Protein Vanille",
    "eggs": "Eier, Größe L",
    "bread": "Vollkornbrot",
    "peanut_butter": "Erdnussbutter, cremig",
    "honey": "Honig",
    "granola": "Knuspermüsli",
    "avocado": "Avocado",
    "chicken": "Hähnchenbrust, roh",
    "rice": "Basmatireis, gekocht",
    "pasta": "Vollkornnudeln, gekocht",
    "potatoes": "Kartoffeln, gekocht",
    "sweet_potato": "Süßkartoffel, gebacken",
    "salmon": "Lachsfilet",
    "beef": "Rinderhack 5 %",
    "tuna": "Thunfisch im eigenen Saft",
    "broccoli": "Brokkoli",
    "salad": "Gemischter Blattsalat",
    "olive_oil": "Olivenöl",
    "tomato_sauce": "Tomatensauce",
    "cheddar": "Cheddar, kräftig",
    "wrap": "Vollkorn-Tortilla-Wrap",
    "hummus": "Hummus",
    "kidney_beans": "Kidneybohnen, Dose",
    "pizza": "Tiefkühlpizza Margherita",
    "cottage_cheese": "Hüttenkäse",
    "apple": "Apfel",
    "protein_bar": "Proteinriegel Schoko",
    "almonds": "Mandeln",
    "dark_chocolate": "Zartbitterschokolade 70 %",
    "rice_cakes": "Reiswaffeln",
}
"""German names of :data:`FOODS`."""

SERVING_LABELS_DE: Final[dict[str, str]] = {
    "1 glass": "1 Glas",
    "1 pot": "1 Becher",
    "1 handful": "1 Handvoll",
    "1 medium": "1 Stück",
    "1 scoop": "1 Messlöffel",
    "1 egg": "1 Ei",
    "1 slice": "1 Scheibe",
    "1 tsp": "1 TL",
    "1 can": "1 Dose",
    "1 tbsp": "1 EL",
    "1 wrap": "1 Wrap",
    "1 pizza": "1 Pizza",
    "1 bar": "1 Riegel",
    "1 row": "1 Reihe",
    "1 cake": "1 Waffel",
}
"""German labels of the servings."""


def food_name(key: str, language: Language) -> str:
    """Name of a demo food in ``language``."""
    return tr(language, FOODS[key].name, FOOD_NAMES_DE[key])


def serving_label(label: str, language: Language) -> str:
    """Label of a serving in ``language``."""
    return tr(language, label, SERVING_LABELS_DE[label])


@dataclass(frozen=True, slots=True)
class MealTemplate:
    """A typical meal: foods with base grams; ``saved`` names a saved meal with exactly these items."""

    items: tuple[tuple[str, float], ...]
    saved: Text | None = None
    weekend_only: bool = False


BREAKFASTS: Final[tuple[MealTemplate, ...]] = (
    MealTemplate(
        (("oats", 70), ("milk", 250), ("blueberries", 80), ("whey", 30)),
        Text("Overnight oats", "Overnight Oats"),
    ),
    MealTemplate(
        (("greek_yogurt", 250), ("granola", 40), ("blueberries", 75), ("honey", 7)),
        Text("Yogurt bowl", "Joghurt-Bowl"),
    ),
    MealTemplate((("eggs", 180), ("bread", 90), ("avocado", 50))),
    MealTemplate((("skyr", 300), ("banana", 120), ("almonds", 15))),
)
LUNCHES: Final[tuple[MealTemplate, ...]] = (
    MealTemplate(
        (("chicken", 180), ("rice", 220), ("broccoli", 150), ("olive_oil", 8)),
        Text("Chicken rice bowl", "Hähnchen-Reis-Bowl"),
    ),
    MealTemplate((("wrap", 124), ("tuna", 120), ("salad", 60), ("hummus", 40))),
    MealTemplate((("pasta", 250), ("beef", 120), ("tomato_sauce", 150), ("cheddar", 15))),
    MealTemplate((("beef", 130), ("kidney_beans", 120), ("rice", 180), ("tomato_sauce", 120))),
)
DINNERS: Final[tuple[MealTemplate, ...]] = (
    MealTemplate((("salmon", 150), ("potatoes", 300), ("broccoli", 150))),
    MealTemplate((("chicken", 170), ("sweet_potato", 300), ("salad", 100), ("olive_oil", 10))),
    MealTemplate((("pasta", 280), ("beef", 130), ("tomato_sauce", 150), ("salad", 80))),
    MealTemplate((("eggs", 240), ("cheddar", 30), ("bread", 45), ("salad", 100))),
    MealTemplate((("pizza", 350), ("salad", 100)), weekend_only=True),
)
SNACKS: Final[tuple[MealTemplate, ...]] = (
    MealTemplate((("protein_bar", 60),)),
    MealTemplate((("apple", 180),)),
    MealTemplate((("cottage_cheese", 200), ("blueberries", 60))),
    MealTemplate((("almonds", 25),)),
    MealTemplate((("dark_chocolate", 20),)),
    MealTemplate((("rice_cakes", 27), ("peanut_butter", 20))),
    MealTemplate(
        (("whey", 30), ("milk", 300), ("banana", 120)), Text("Post-workout shake", "Shake nach dem Training")
    ),
)

SAVED_MEALS: Final[tuple[MealTemplate, ...]] = tuple(
    template for template in (*BREAKFASTS, *LUNCHES, *DINNERS, *SNACKS) if template.saved
)
"""Templates that become saved meals."""


@dataclass(frozen=True, slots=True)
class DemoExercise:
    """An exercise of the built-in library (by slug) with its targets and the weight the demo person starts with."""

    slug: str
    sets: int
    rep_min: int
    rep_max: int
    start_kg: float
    step_kg: float = 2.5
    rest_s: int = 90
    warmups: bool = False
    """Two warm-up sets before the working sets (the first big lift of a session)."""


@dataclass(frozen=True, slots=True)
class DemoRoutine:
    """A routine of the demo plan."""

    name: Text
    exercises: tuple[DemoExercise, ...] = field(default=())


PLAN_NAME: Final = Text("Upper / Lower", "Oberkörper / Unterkörper")
PLAN_NOTE: Final = Text(
    "Four sessions a week, double progression: add weight once every set reaches the top of the range.",
    "Vier Einheiten pro Woche, doppelte Progression: mehr Gewicht, sobald jeder Satz das obere Ende erreicht.",
)

ROUTINES: Final[tuple[DemoRoutine, ...]] = (
    DemoRoutine(
        Text("Upper A", "Oberkörper A"),
        (
            DemoExercise("bankdruecken", 3, 6, 8, 72.5, rest_s=150, warmups=True),
            DemoExercise("langhantelrudern", 3, 8, 10, 60),
            DemoExercise("schulterdruecken-kurzhantel", 3, 8, 12, 20, step_kg=2),
            DemoExercise("latziehen", 3, 8, 12, 55),
            DemoExercise("seitheben-kurzhantel", 3, 12, 20, 8, step_kg=1, rest_s=60),
            DemoExercise("trizepsdruecken-kabel", 2, 10, 15, 25, rest_s=60),
        ),
    ),
    DemoRoutine(
        Text("Lower A", "Unterkörper A"),
        (
            DemoExercise("kniebeuge", 3, 5, 8, 85, rest_s=180, warmups=True),
            DemoExercise("rumaenisches-kreuzheben", 3, 8, 10, 70, rest_s=120),
            DemoExercise("beinpresse", 3, 10, 15, 140, step_kg=10),
            DemoExercise("beinbeuger-liegend", 3, 10, 15, 35),
            DemoExercise("wadenheben-stehend", 3, 10, 15, 60, step_kg=5, rest_s=60),
            DemoExercise("kabelcrunches", 3, 12, 15, 35, rest_s=60),
        ),
    ),
    DemoRoutine(
        Text("Upper B", "Oberkörper B"),
        (
            DemoExercise("schraegbankdruecken-kurzhantel", 3, 8, 12, 24, step_kg=2, rest_s=120, warmups=True),
            DemoExercise("rudern-kabel", 3, 8, 12, 60),
            DemoExercise("cable-crossover", 3, 12, 15, 12.5, step_kg=1.25, rest_s=60),
            DemoExercise("face-pulls", 3, 12, 20, 20, rest_s=60),
            DemoExercise("sz-curls", 3, 8, 12, 27.5, rest_s=60),
            DemoExercise("ueberkopf-trizepsstrecken-kabel", 3, 10, 15, 20, rest_s=60),
        ),
    ),
    DemoRoutine(
        Text("Lower B", "Unterkörper B"),
        (
            DemoExercise("kreuzheben", 3, 4, 6, 120, step_kg=5, rest_s=180, warmups=True),
            DemoExercise("bulgarische-kniebeuge", 3, 8, 12, 16, step_kg=2),
            DemoExercise("beinstrecker", 3, 10, 15, 50, rest_s=60),
            DemoExercise("beinbeuger-sitzend", 3, 10, 15, 45, rest_s=60),
            DemoExercise("hip-thrust", 3, 8, 12, 90, step_kg=5),
            DemoExercise("wadenheben-sitzend", 3, 12, 15, 40, step_kg=5, rest_s=60),
        ),
    ),
)
"""The demo's training plan (exercises from the built-in library, shown in the user's language)."""

WORKOUT_NOTES: Final[tuple[Text, ...]] = (
    Text("Felt strong today, slept well.", "Heute stark gefühlt, gut geschlafen."),
    Text("Short on time - kept the rest periods tight.", "Wenig Zeit - kurze Pausen gemacht."),
    Text("Gym was busy, swapped the order of two exercises.", "Studio war voll, zwei Übungen getauscht."),
    Text("Low energy after a long day at work.", "Wenig Energie nach einem langen Arbeitstag."),
    Text("New top set on the first lift!", "Neuer Bestwert bei der ersten Übung!"),
)
