# SPDX-License-Identifier: AGPL-3.0-only

"""Adapter ``foods.FoodSource`` / ``fake``: about 40 common foods with realistic values, no network.

Used by the ``demo``/``cloud`` profiles and the tests; names and serving labels follow the user's language. Values
per 100 g are rounded averages of the German food tables (BLS) and USDA; a few products carry made-up EAN-13
barcodes (prefix ``400000000``) for barcode tests.
"""

from typing import Final

from halewise.core.i18n import DEFAULT_LANGUAGE, Language
from halewise.core.registry import adapter
from halewise.core.runtime import Scope
from halewise.modules.foods.ports import Serving, SourceFood, complete_nutrients

type _Row = tuple[str, str, str | None, str | None, tuple[tuple[str, float], ...], dict[str, float]]

_ROWS: Final[tuple[_Row, ...]] = (
    # slug, name, brand, barcode, servings, nutrients per 100 g
    ("skyr", "Skyr natur", "Hofmolkerei", "4000000000013", (("1 Becher", 150), ("1 großer Becher", 450)),
     {"kcal": 65, "protein": 11, "fat": 0.2, "saturated_fat": 0.1, "carbs": 4, "sugar": 4, "fiber": 0, "salt": 0.1,
      "calcium": 100, "vitamin_b2": 0.2, "vitamin_b12": 0.4, "phosphorus": 150, "potassium": 150, "iodine": 10}),
    ("magerquark", "Magerquark", "Hofmolkerei", "4000000000020", (("1 Packung", 250), ("1 EL", 30)),
     {"kcal": 67, "protein": 12, "fat": 0.2, "saturated_fat": 0.1, "carbs": 4, "sugar": 4, "fiber": 0, "salt": 0.1,
      "calcium": 92, "vitamin_b2": 0.3, "vitamin_b12": 1.0, "phosphorus": 160, "potassium": 160}),
    ("ei", "Ei (Hühnerei)", None, None, (("1 Ei (M)", 55),),
     {"kcal": 143, "protein": 12.6, "fat": 9.5, "saturated_fat": 3.1, "carbs": 0.7, "sugar": 0.4, "fiber": 0,
      "salt": 0.36, "vitamin_a": 160, "vitamin_d": 2, "vitamin_e": 1.1, "vitamin_b2": 0.46, "vitamin_b5": 1.5,
      "vitamin_b7": 20, "vitamin_b9": 47, "vitamin_b12": 0.9, "calcium": 56, "iron": 1.8, "zinc": 1.3,
      "phosphorus": 198, "potassium": 138, "selenium": 31, "iodine": 10, "cholesterol": 372}),
    ("haferflocken", "Haferflocken (Vollkorn)", "Kornmühle", "4000000000037", (("1 Portion", 50), ("1 EL", 10)),
     {"kcal": 372, "protein": 13.5, "fat": 7, "saturated_fat": 1.3, "carbs": 58.7, "sugar": 0.7, "fiber": 10,
      "salt": 0.02, "vitamin_b1": 0.6, "vitamin_b6": 0.15, "vitamin_e": 0.8, "magnesium": 130, "iron": 4.2,
      "zinc": 4, "phosphorus": 400, "potassium": 360, "copper": 0.4, "manganese": 3.7, "selenium": 10}),
    ("banane", "Banane", None, None, (("1 Banane (mittel)", 120),),
     {"kcal": 93, "protein": 1.1, "fat": 0.2, "saturated_fat": 0.1, "carbs": 20, "sugar": 17, "fiber": 2,
      "salt": 0, "vitamin_c": 10, "vitamin_b6": 0.36, "vitamin_b9": 20, "potassium": 360, "magnesium": 30,
      "manganese": 0.3}),
    ("apfel", "Apfel", None, None, (("1 Apfel (mittel)", 180),),
     {"kcal": 54, "protein": 0.3, "fat": 0.2, "saturated_fat": 0, "carbs": 12, "sugar": 10, "fiber": 2.3,
      "salt": 0, "vitamin_c": 8, "vitamin_e": 0.5, "potassium": 110}),
    ("vollkornbrot", "Vollkornbrot", None, None, (("1 Scheibe", 50),),
     {"kcal": 216, "protein": 7, "fat": 1.2, "saturated_fat": 0.2, "carbs": 39, "sugar": 3, "fiber": 8,
      "salt": 1.1, "vitamin_b1": 0.2, "vitamin_b9": 30, "iron": 2.5, "magnesium": 60, "zinc": 1.8, "potassium": 250}),
    ("haehnchenbrust", "Hähnchenbrust (roh)", None, None, (("1 Filet", 150),),
     {"kcal": 110, "protein": 23.5, "fat": 1.5, "saturated_fat": 0.4, "carbs": 0, "sugar": 0, "fiber": 0,
      "salt": 0.15, "vitamin_b3": 10, "vitamin_b6": 0.6, "vitamin_b12": 0.4, "phosphorus": 210, "potassium": 370,
      "selenium": 23, "zinc": 0.7, "iron": 0.4, "cholesterol": 73}),
    ("reis-gekocht", "Reis (gekocht)", None, None, (("1 Portion", 200),),
     {"kcal": 130, "protein": 2.7, "fat": 0.3, "saturated_fat": 0.1, "carbs": 28, "sugar": 0.1, "fiber": 0.4,
      "salt": 0, "magnesium": 12, "manganese": 0.5, "phosphorus": 43}),
    ("nudeln-gekocht", "Nudeln (gekocht)", None, None, (("1 Portion", 250),),
     {"kcal": 150, "protein": 5.8, "fat": 0.9, "saturated_fat": 0.2, "carbs": 29, "sugar": 0.6, "fiber": 1.8,
      "salt": 0, "magnesium": 18, "iron": 0.5, "selenium": 26}),
    ("milch-15", "Milch 1,5 %", None, None, (("1 Glas", 200),),
     {"kcal": 47, "protein": 3.4, "fat": 1.5, "saturated_fat": 1, "carbs": 4.8, "sugar": 4.8, "fiber": 0,
      "salt": 0.1, "calcium": 120, "vitamin_b2": 0.18, "vitamin_b12": 0.4, "iodine": 11, "potassium": 150,
      "phosphorus": 92}),
    ("butter", "Butter", None, None, (("1 Portion", 10),),
     {"kcal": 741, "protein": 0.7, "fat": 83, "saturated_fat": 52, "carbs": 0.6, "sugar": 0.6, "fiber": 0,
      "salt": 0.02, "vitamin_a": 650, "vitamin_d": 1.2, "vitamin_e": 2, "cholesterol": 215}),
    ("olivenoel", "Olivenöl", None, None, (("1 EL", 10),),
     {"kcal": 884, "protein": 0, "fat": 100, "saturated_fat": 14, "carbs": 0, "sugar": 0, "fiber": 0, "salt": 0,
      "vitamin_e": 14, "vitamin_k": 60}),
    ("lachs", "Lachs (roh)", None, None, (("1 Filet", 125),),
     {"kcal": 208, "protein": 20, "fat": 13.4, "saturated_fat": 3.1, "carbs": 0, "sugar": 0, "fiber": 0,
      "salt": 0.15, "vitamin_d": 8, "vitamin_b3": 8, "vitamin_b6": 0.6, "vitamin_b12": 3.2, "selenium": 24,
      "iodine": 30, "phosphorus": 240, "potassium": 360, "cholesterol": 55}),
    ("brokkoli", "Brokkoli", None, None, (("1 Portion", 200),),
     {"kcal": 34, "protein": 2.8, "fat": 0.4, "saturated_fat": 0.1, "carbs": 2.7, "sugar": 1.7, "fiber": 2.6,
      "salt": 0.08, "vitamin_c": 89, "vitamin_k": 101, "vitamin_a": 31, "vitamin_b9": 63, "calcium": 47,
      "potassium": 316, "magnesium": 21, "iron": 0.7}),
    ("kartoffeln", "Kartoffeln (gekocht)", None, None, (("1 Kartoffel (mittel)", 100), ("1 Portion", 250)),
     {"kcal": 72, "protein": 2, "fat": 0.1, "saturated_fat": 0, "carbs": 15.6, "sugar": 0.8, "fiber": 1.8,
      "salt": 0, "vitamin_c": 12, "vitamin_b6": 0.3, "potassium": 380, "magnesium": 20}),
    ("whey", "Whey Protein Vanille", "Muskelwerk", "4000000000044", (("1 Messlöffel", 30),),
     {"kcal": 380, "protein": 78, "fat": 6, "saturated_fat": 3.5, "carbs": 6, "sugar": 5, "fiber": 0, "salt": 0.5,
      "calcium": 500, "potassium": 500, "magnesium": 80}),
    ("joghurt", "Naturjoghurt 3,5 %", None, None, (("1 Becher", 150),),
     {"kcal": 66, "protein": 3.9, "fat": 3.5, "saturated_fat": 2.3, "carbs": 4.6, "sugar": 4.6, "fiber": 0,
      "salt": 0.1, "calcium": 120, "vitamin_b2": 0.18, "vitamin_b12": 0.4, "iodine": 9}),
    ("griechischer-joghurt", "Griechischer Joghurt 10 %", None, None, (("1 Becher", 150),),
     {"kcal": 122, "protein": 6, "fat": 10, "saturated_fat": 7, "carbs": 3.5, "sugar": 3.5, "fiber": 0,
      "salt": 0.1, "calcium": 110}),
    ("huettenkaese", "Hüttenkäse", None, None, (("1 Becher", 200),),
     {"kcal": 98, "protein": 12, "fat": 4.3, "saturated_fat": 2.7, "carbs": 2.6, "sugar": 2.6, "fiber": 0,
      "salt": 0.8, "calcium": 83, "vitamin_b12": 0.6, "selenium": 9, "phosphorus": 160}),
    ("gouda", "Gouda (mittelalt)", None, None, (("1 Scheibe", 25),),
     {"kcal": 356, "protein": 25, "fat": 27, "saturated_fat": 17.6, "carbs": 2, "sugar": 0, "fiber": 0,
      "salt": 2, "calcium": 700, "vitamin_a": 165, "vitamin_b12": 1.5, "zinc": 3.9, "phosphorus": 546}),
    ("mozzarella", "Mozzarella", None, None, (("1 Kugel", 125),),
     {"kcal": 254, "protein": 18, "fat": 20, "saturated_fat": 13, "carbs": 1, "sugar": 1, "fiber": 0, "salt": 0.5,
      "calcium": 505, "vitamin_a": 180, "phosphorus": 354}),
    ("thunfisch", "Thunfisch im eigenen Saft", None, None, (("1 Dose (abgetropft)", 140),),
     {"kcal": 116, "protein": 26, "fat": 1, "saturated_fat": 0.3, "carbs": 0, "sugar": 0, "fiber": 0, "salt": 0.9,
      "vitamin_d": 1.7, "vitamin_b3": 13, "vitamin_b12": 3, "selenium": 80, "iodine": 15, "phosphorus": 217}),
    ("rinderhack", "Rinderhackfleisch (roh)", None, None, (("1 Packung", 500), ("1 Portion", 125)),
     {"kcal": 254, "protein": 17.2, "fat": 20, "saturated_fat": 8, "carbs": 0, "sugar": 0, "fiber": 0,
      "salt": 0.17, "vitamin_b12": 2.1, "vitamin_b3": 4.2, "zinc": 4.2, "iron": 2, "selenium": 15,
      "potassium": 270, "phosphorus": 158, "cholesterol": 71}),
    ("linsen", "Linsen (gekocht)", None, None, (("1 Portion", 200),),
     {"kcal": 116, "protein": 9, "fat": 0.4, "saturated_fat": 0.1, "carbs": 12.2, "sugar": 1.8, "fiber": 7.9,
      "salt": 0, "vitamin_b9": 181, "vitamin_b1": 0.17, "iron": 3.3, "magnesium": 36, "zinc": 1.3,
      "potassium": 369, "phosphorus": 180, "manganese": 0.5, "copper": 0.25}),
    ("kichererbsen", "Kichererbsen (gekocht)", None, None, (("1 Dose (abgetropft)", 240),),
     {"kcal": 164, "protein": 8.9, "fat": 2.6, "saturated_fat": 0.3, "carbs": 19.8, "sugar": 4.8, "fiber": 7.6,
      "salt": 0, "vitamin_b9": 172, "iron": 2.9, "magnesium": 48, "zinc": 1.5, "potassium": 291,
      "phosphorus": 168, "manganese": 1, "copper": 0.35}),
    ("tofu", "Tofu natur", None, None, (("1 Packung", 200),),
     {"kcal": 144, "protein": 15.8, "fat": 8.7, "saturated_fat": 1.3, "carbs": 1.4, "sugar": 0.6, "fiber": 2.3,
      "salt": 0.03, "calcium": 350, "iron": 2.7, "magnesium": 58, "zinc": 1.6, "selenium": 17}),
    ("erdnussbutter", "Erdnussbutter", None, None, (("1 EL", 15),),
     {"kcal": 588, "protein": 25, "fat": 50, "saturated_fat": 10, "carbs": 14, "sugar": 6, "fiber": 6,
      "salt": 0.4, "vitamin_e": 9, "vitamin_b3": 13, "magnesium": 170, "zinc": 2.9, "potassium": 650}),
    ("mandeln", "Mandeln", None, None, (("1 Handvoll", 30),),
     {"kcal": 579, "protein": 21, "fat": 50, "saturated_fat": 3.8, "carbs": 9.1, "sugar": 4.4, "fiber": 12.5,
      "salt": 0, "vitamin_e": 25.6, "vitamin_b2": 1.1, "calcium": 269, "magnesium": 270, "iron": 3.7,
      "zinc": 3.1, "potassium": 733, "phosphorus": 481, "manganese": 2.2, "copper": 1}),
    ("walnuesse", "Walnüsse", None, None, (("1 Handvoll", 30),),
     {"kcal": 654, "protein": 15, "fat": 65, "saturated_fat": 6.1, "carbs": 7, "sugar": 2.6, "fiber": 6.7,
      "salt": 0, "vitamin_b6": 0.54, "vitamin_b9": 98, "magnesium": 158, "manganese": 3.4, "copper": 1.6,
      "phosphorus": 346, "potassium": 441}),
    ("avocado", "Avocado", None, None, (("1 Avocado", 150),),
     {"kcal": 160, "protein": 2, "fat": 15, "saturated_fat": 2.1, "carbs": 1.8, "sugar": 0.7, "fiber": 6.7,
      "salt": 0.02, "vitamin_k": 21, "vitamin_e": 2.1, "vitamin_c": 10, "vitamin_b9": 81, "vitamin_b5": 1.4,
      "potassium": 485, "magnesium": 29}),
    ("tomate", "Tomate", None, None, (("1 Tomate", 120),),
     {"kcal": 18, "protein": 0.9, "fat": 0.2, "saturated_fat": 0, "carbs": 2.6, "sugar": 2.6, "fiber": 1.2,
      "salt": 0.01, "vitamin_c": 14, "vitamin_a": 42, "vitamin_k": 7.9, "potassium": 237}),
    ("gurke", "Salatgurke", None, None, (("1 Gurke", 400),),
     {"kcal": 15, "protein": 0.7, "fat": 0.1, "saturated_fat": 0, "carbs": 2.1, "sugar": 1.7, "fiber": 0.5,
      "salt": 0.01, "vitamin_k": 16, "vitamin_c": 3, "potassium": 147}),
    ("karotte", "Karotte", None, None, (("1 Karotte", 80),),
     {"kcal": 41, "protein": 0.9, "fat": 0.2, "saturated_fat": 0, "carbs": 6.8, "sugar": 4.7, "fiber": 2.8,
      "salt": 0.17, "vitamin_a": 835, "vitamin_k": 13, "vitamin_c": 6, "potassium": 320}),
    ("spinat", "Spinat (roh)", None, None, (("1 Portion", 100),),
     {"kcal": 23, "protein": 2.9, "fat": 0.4, "saturated_fat": 0.1, "carbs": 1.4, "sugar": 0.4, "fiber": 2.2,
      "salt": 0.2, "vitamin_a": 469, "vitamin_k": 483, "vitamin_c": 28, "vitamin_b9": 194, "vitamin_e": 2,
      "iron": 2.7, "magnesium": 79, "calcium": 99, "potassium": 558, "manganese": 0.9}),
    ("paprika", "Paprika rot", None, None, (("1 Paprika", 160),),
     {"kcal": 31, "protein": 1, "fat": 0.3, "saturated_fat": 0, "carbs": 3.9, "sugar": 3.9, "fiber": 2.1,
      "salt": 0.01, "vitamin_c": 128, "vitamin_a": 157, "vitamin_b6": 0.29, "vitamin_e": 1.6, "potassium": 211}),
    ("orange", "Orange", None, None, (("1 Orange", 150),),
     {"kcal": 47, "protein": 0.9, "fat": 0.1, "saturated_fat": 0, "carbs": 9.4, "sugar": 9.4, "fiber": 2.4,
      "salt": 0, "vitamin_c": 53, "vitamin_b9": 30, "potassium": 181, "calcium": 40}),
    ("blaubeeren", "Heidelbeeren", None, None, (("1 Schale", 125),),
     {"kcal": 57, "protein": 0.7, "fat": 0.3, "saturated_fat": 0, "carbs": 12.1, "sugar": 10, "fiber": 2.4,
      "salt": 0, "vitamin_c": 10, "vitamin_k": 19, "manganese": 0.3}),
    ("erdbeeren", "Erdbeeren", None, None, (("1 Schale", 250),),
     {"kcal": 32, "protein": 0.7, "fat": 0.3, "saturated_fat": 0, "carbs": 5.7, "sugar": 4.9, "fiber": 2,
      "salt": 0, "vitamin_c": 59, "vitamin_b9": 24, "potassium": 153, "manganese": 0.4}),
    ("honig", "Honig", None, None, (("1 TL", 8),),
     {"kcal": 304, "protein": 0.3, "fat": 0, "saturated_fat": 0, "carbs": 82, "sugar": 82, "fiber": 0.2,
      "salt": 0.01}),
    ("zartbitterschokolade", "Zartbitterschokolade 70 %", "Kakaowerk", "4000000000051", (("1 Rippe", 10),),
     {"kcal": 598, "protein": 7.8, "fat": 43, "saturated_fat": 24, "carbs": 35, "sugar": 24, "fiber": 11,
      "salt": 0.05, "iron": 12, "magnesium": 228, "zinc": 3.3, "copper": 1.8, "manganese": 1.9,
      "potassium": 715}),
    ("broetchen", "Weizenbrötchen", None, None, (("1 Brötchen", 60),),
     {"kcal": 270, "protein": 9, "fat": 1.5, "saturated_fat": 0.3, "carbs": 54, "sugar": 2, "fiber": 3,
      "salt": 1.3, "vitamin_b1": 0.1, "iron": 1, "magnesium": 25}),
    ("bier", "Bier (Pils)", None, None, (("1 Flasche", 500),),
     {"kcal": 42, "protein": 0.5, "fat": 0, "saturated_fat": 0, "carbs": 3.1, "sugar": 0, "fiber": 0,
      "salt": 0.01, "vitamin_b2": 0.03, "potassium": 40}),
)  # fmt: skip

_ENGLISH: Final[dict[str, tuple[str, tuple[str, ...]]]] = {
    # slug: English name, English serving labels (same order as in _ROWS)
    "skyr": ("Skyr, plain", ("1 pot", "1 large pot")),
    "magerquark": ("Low-fat quark", ("1 pack", "1 tbsp")),
    "ei": ("Egg (chicken)", ("1 egg (M)",)),
    "haferflocken": ("Rolled oats (wholegrain)", ("1 portion", "1 tbsp")),
    "banane": ("Banana", ("1 banana (medium)",)),
    "apfel": ("Apple", ("1 apple (medium)",)),
    "vollkornbrot": ("Wholegrain bread", ("1 slice",)),
    "haehnchenbrust": ("Chicken breast (raw)", ("1 fillet",)),
    "reis-gekocht": ("Rice (cooked)", ("1 portion",)),
    "nudeln-gekocht": ("Pasta (cooked)", ("1 portion",)),
    "milch-15": ("Milk 1.5 %", ("1 glass",)),
    "butter": ("Butter", ("1 portion",)),
    "olivenoel": ("Olive oil", ("1 tbsp",)),
    "lachs": ("Salmon (raw)", ("1 fillet",)),
    "brokkoli": ("Broccoli", ("1 portion",)),
    "kartoffeln": ("Potatoes (boiled)", ("1 potato (medium)", "1 portion")),
    "whey": ("Whey protein vanilla", ("1 scoop",)),
    "joghurt": ("Plain yoghurt 3.5 %", ("1 pot",)),
    "griechischer-joghurt": ("Greek yoghurt 10 %", ("1 pot",)),
    "huettenkaese": ("Cottage cheese", ("1 pot",)),
    "gouda": ("Gouda (medium-aged)", ("1 slice",)),
    "mozzarella": ("Mozzarella", ("1 ball",)),
    "thunfisch": ("Tuna in its own juice", ("1 can (drained)",)),
    "rinderhack": ("Minced beef (raw)", ("1 pack", "1 portion")),
    "linsen": ("Lentils (cooked)", ("1 portion",)),
    "kichererbsen": ("Chickpeas (cooked)", ("1 can (drained)",)),
    "tofu": ("Tofu, plain", ("1 pack",)),
    "erdnussbutter": ("Peanut butter", ("1 tbsp",)),
    "mandeln": ("Almonds", ("1 handful",)),
    "walnuesse": ("Walnuts", ("1 handful",)),
    "avocado": ("Avocado", ("1 avocado",)),
    "tomate": ("Tomato", ("1 tomato",)),
    "gurke": ("Cucumber", ("1 cucumber",)),
    "karotte": ("Carrot", ("1 carrot",)),
    "spinat": ("Spinach (raw)", ("1 portion",)),
    "paprika": ("Red bell pepper", ("1 pepper",)),
    "orange": ("Orange", ("1 orange",)),
    "blaubeeren": ("Blueberries", ("1 punnet",)),
    "erdbeeren": ("Strawberries", ("1 punnet",)),
    "honig": ("Honey", ("1 tsp",)),
    "zartbitterschokolade": ("Dark chocolate 70 %", ("1 row",)),
    "broetchen": ("Wheat roll", ("1 roll",)),
    "bier": ("Beer (pilsner)", ("1 bottle",)),
}
"""English names and serving labels of the fake foods (the German ones are in the rows)."""


def _food(row: _Row, language: Language = "de") -> SourceFood:
    slug, name, brand, barcode, servings, nutrients = row
    if language != "de":
        name, labels = _ENGLISH[slug]
        servings = tuple((label, grams) for label, (_, grams) in zip(labels, servings, strict=True))
    return SourceFood(
        source="fake",
        source_id=slug,
        barcode=barcode,
        name=name,
        brand=brand,
        nutrients=complete_nutrients(nutrients),
        servings=[Serving(label=label, grams=grams) for label, grams in servings],
    )


FOODS: Final[tuple[SourceFood, ...]] = tuple(_food(row) for row in _ROWS)
"""All fake foods with German names (the language of the food tables they come from)."""

FOODS_EN: Final[tuple[SourceFood, ...]] = tuple(_food(row, "en") for row in _ROWS)
"""All fake foods with English names (same order, IDs and values as :data:`FOODS`)."""


def foods(language: Language) -> tuple[SourceFood, ...]:
    """Return the fake foods with names and serving labels in ``language``."""
    return FOODS if language == "de" else FOODS_EN


def _text(food: SourceFood) -> str:
    return f"{food.name} {food.brand or ''}".casefold()


class FakeFoodSource:
    """In-memory food database (deterministic, offline) that answers in the user's language.

    A search matches the German and the English names, so "Haferflocken" and "oats" both find the oats.
    """

    def __init__(self, scope: Scope | None = None) -> None:
        self._scope = scope

    async def _language(self) -> Language:
        return await self._scope.language() if self._scope is not None else DEFAULT_LANGUAGE

    async def search(self, query: str, limit: int = 20) -> list[SourceFood]:
        """Return foods whose name (German or English) or brand contains every word of ``query``."""
        words = query.casefold().split()
        if not words:
            return []
        found = [
            food
            for food, german, english in zip(foods(await self._language()), FOODS, FOODS_EN, strict=True)
            if any(all(word in _text(item) for word in words) for item in (german, english))
        ]
        return found[:limit]

    async def by_barcode(self, barcode: str) -> SourceFood | None:
        """Return the fake product with this barcode."""
        return next((food for food in foods(await self._language()) if food.barcode == barcode), None)


@adapter("foods.FoodSource", "fake")
def fake(scope: Scope) -> FakeFoodSource:
    """Build the fake source (it reads the user's language from the scope)."""
    return FakeFoodSource(scope)
