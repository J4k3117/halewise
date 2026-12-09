# SPDX-License-Identifier: AGPL-3.0-only

"""Mapping details of the real adapters: units, servings, request parameters."""

from typing import Any

import pytest
import respx

from halewise.core.i18n import Language
from halewise.modules.foods.adapters import open_food_facts, usda
from halewise.modules.foods.adapters.fake import FOODS
from halewise.modules.foods.adapters.http import new_client, to_float
from halewise.modules.foods.ports import NUTRIENT_CODES


def test_open_food_facts_units_are_converted(off_skyr: dict[str, Any]) -> None:
    food = open_food_facts.parse_product(off_skyr)
    assert food is not None
    assert food.name == "Skyr Natur"
    assert food.brand == "Milbona"
    assert food.barcode == "4023600001234"
    assert food.nutrients["kcal"] == 63
    assert food.nutrients["calcium"] == pytest.approx(120)
    assert food.nutrients["vitamin_b12"] == pytest.approx(0.5)
    assert food.nutrients["sodium"] == pytest.approx(52)
    assert "iron" not in food.nutrients  # unknown stays unknown
    assert [(s.label, s.grams) for s in food.servings] == [("1 Becher (150 g)", 150), ("1 package", 450)]
    assert food.image_url is not None
    assert food.image_url.startswith("https://")


def test_open_food_facts_energy_falls_back_to_kilojoules() -> None:
    food = open_food_facts.parse_product(
        {"code": "123", "product_name": "Brot", "nutriments": {"energy_100g": 1046}, "serving_size": "50 g"}
    )
    assert food is not None
    assert food.nutrients["kcal"] == pytest.approx(250, abs=0.1)
    assert food.servings == []  # serving size without a quantity


def test_plain_serving_size_gets_a_generic_label() -> None:
    product = {"serving_size": "30 g", "serving_quantity": 30, "product_quantity": 500}
    english = open_food_facts.parse_servings(product)
    german = open_food_facts.parse_servings(product, "de")
    assert [(s.label, s.grams) for s in english] == [("1 serving", 30), ("1 package", 500)]
    assert [(s.label, s.grams) for s in german] == [("1 Portion", 30), ("1 Packung", 500)]


def test_usda_serving_without_household_text_gets_a_generic_label() -> None:
    food = {"fdcId": 1, "description": "Yogurt", "servingSize": 150, "servingSizeUnit": "g"}
    assert [s.label for s in usda.parse_servings(food)] == ["1 serving"]
    assert [s.label for s in usda.parse_servings(food, "de")] == ["1 Portion"]


def test_products_without_name_are_skipped(off_no_name: dict[str, Any]) -> None:
    assert open_food_facts.parse_product(off_no_name) is None


def test_usda_nutrients_are_mapped_by_number(usda_oats: dict[str, Any]) -> None:
    food = usda.parse_food(usda_oats)
    assert food is not None
    assert food.source_id == "173904"
    n = food.nutrients
    assert n["kcal"] == 379
    assert n["carbs"] == pytest.approx(67.7 - 10.1)  # available carbohydrates
    assert n["fiber"] == pytest.approx(10.1)
    assert n["vitamin_b9"] == 32
    assert n["selenium"] == pytest.approx(28.9)
    assert n["salt"] == pytest.approx(0.015)
    assert "vitamin_a" not in n  # IU is not converted
    assert [(s.label, s.grams) for s in food.servings] == [("1 cup", 81)]


def test_usda_branded_serving_and_barcode(usda_branded: dict[str, Any]) -> None:
    food = usda.parse_food(usda_branded)
    assert food is not None
    assert food.barcode == "0004023600001234"
    assert food.brand == "Example Dairy"
    assert [(s.label, s.grams) for s in food.servings] == [("1 container", 170)]


def test_usda_energy_falls_back_to_atwater_and_kilojoules() -> None:
    atwater = usda.parse_nutrients([{"nutrientNumber": "958", "unitName": "KCAL", "value": 120}])
    assert atwater["kcal"] == 120
    kilojoules = usda.parse_nutrients([{"nutrientNumber": "268", "unitName": "kJ", "value": 418.4}])
    assert kilojoules["kcal"] == pytest.approx(100)


async def test_open_food_facts_identifies_itself_and_asks_in_german(off_skyr: dict[str, Any]) -> None:
    async with new_client() as client:
        with respx.mock() as router:
            route = router.get(open_food_facts.SEARCH_URL).respond(200, json={"hits": [off_skyr]})
            await open_food_facts.OpenFoodFactsSource(client).search("skyr", 5)
    request = route.calls.last.request
    assert request.headers["User-Agent"].startswith("Halewise/")
    assert request.headers["User-Agent"].endswith("(self-hosted)")
    assert request.url.params["langs"] == "de"
    assert request.url.params["q"] == "skyr"
    assert request.url.params["page_size"] == "5"


class _German:
    async def language(self) -> Language:
        return "de"


async def test_sources_label_generic_servings_in_the_users_language(off_skyr: dict[str, Any]) -> None:
    async with new_client() as client:
        with respx.mock() as router:
            router.get(open_food_facts.SEARCH_URL).respond(200, json={"hits": [off_skyr]})
            foods = await open_food_facts.OpenFoodFactsSource(client, _German()).search("skyr", 5)
    assert [s.label for s in foods[0].servings] == ["1 Becher (150 g)", "1 Packung"]


async def test_usda_sends_the_api_key() -> None:
    async with new_client() as client:
        with respx.mock() as router:
            route = router.get(usda.SEARCH_URL).respond(200, json={"foods": []})
            await usda.UsdaSource(client, "my-key").search("oats", 5)
    params = route.calls.last.request.url.params
    assert params["api_key"] == "my-key"
    assert params["dataType"] == usda.GENERIC_TYPES


async def test_garbage_answers_are_tolerated() -> None:
    async with new_client() as client:
        with respx.mock() as router:
            router.get(open_food_facts.SEARCH_URL).respond(200, json={"products": [1, None, {"code": "x"}]})
            assert await open_food_facts.OpenFoodFactsSource(client).search("x", 5) == []
            router.get(usda.SEARCH_URL).respond(200, json={"foods": "nope"})
            assert await usda.UsdaSource(client).search("x", 5) == []


@pytest.mark.parametrize(
    ("value", "expected"), [(1, 1.0), ("2,5", 2.5), ("abc", None), (None, None), (True, None)]
)
def test_to_float(value: object, expected: float | None) -> None:
    assert to_float(value) == expected


def test_fake_foods_are_plausible() -> None:
    assert len(FOODS) >= 40
    assert len({food.source_id for food in FOODS}) == len(FOODS)
    for food in FOODS:
        n = food.nutrients
        assert set(n) <= NUTRIENT_CODES
        if food.source_id == "bier":
            continue  # most of its energy is alcohol
        macros_kcal = 4 * n["protein"] + 9 * n["fat"] + 4 * n["carbs"] + 2 * n.get("fiber", 0)
        # rounding aside, the label energy matches the macros
        assert macros_kcal == pytest.approx(n["kcal"], rel=0.25, abs=12), food.name
        assert n.get("sugar", 0) <= n["carbs"] + 0.01, food.name
        assert n.get("saturated_fat", 0) <= n["fat"] + 0.01, food.name
    assert sum(1 for food in FOODS if food.barcode) >= 4
