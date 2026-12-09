# SPDX-License-Identifier: AGPL-3.0-only

"""Recorded-style answers of Open Food Facts and USDA FoodData Central (trimmed to the fields we read)."""

from typing import Any

import pytest

OFF_SKYR: dict[str, Any] = {
    "code": "4023600001234",
    "product_name": "Skyr Natur",
    "product_name_de": "Skyr Natur",
    "brands": "Milbona, Lidl",
    "serving_size": "1 Becher (150 g)",
    "serving_quantity": "150",
    "product_quantity": 450,
    "product_quantity_unit": "g",
    "image_front_small_url": "https://images.openfoodfacts.org/images/products/402/360/000/1234/front_de.3.200.jpg",
    "nutriments": {
        "energy-kcal_100g": 63,
        "energy_100g": 264,
        "proteins_100g": 11,
        "fat_100g": 0.2,
        "saturated-fat_100g": 0.1,
        "carbohydrates_100g": 3.9,
        "sugars_100g": 3.9,
        "salt_100g": 0.13,
        "sodium_100g": 0.052,
        "calcium_100g": 0.12,
        "vitamin-b12_100g": 0.0000005,
    },
}
"""A product as Open Food Facts returns it (values per 100 g in grams)."""

OFF_NO_NAME: dict[str, Any] = {"code": "4000000999999", "nutriments": {"energy-kcal_100g": 100}}

USDA_OATS: dict[str, Any] = {
    "fdcId": 173904,
    "description": "Cereals, oats, regular and quick, not fortified, dry",
    "dataType": "SR Legacy",
    "foodNutrients": [
        {"nutrientId": 1008, "nutrientNumber": "208", "unitName": "KCAL", "value": 379},
        {"nutrientId": 1003, "nutrientNumber": "203", "unitName": "G", "value": 13.2},
        {"nutrientId": 1004, "nutrientNumber": "204", "unitName": "G", "value": 6.52},
        {"nutrientId": 1258, "nutrientNumber": "606", "unitName": "G", "value": 1.11},
        {"nutrientId": 1005, "nutrientNumber": "205", "unitName": "G", "value": 67.7},
        {"nutrientId": 1079, "nutrientNumber": "291", "unitName": "G", "value": 10.1},
        {"nutrientId": 2000, "nutrientNumber": "269", "unitName": "G", "value": 0.99},
        {"nutrientId": 1093, "nutrientNumber": "307", "unitName": "MG", "value": 6},
        {"nutrientId": 1089, "nutrientNumber": "303", "unitName": "MG", "value": 4.25},
        {"nutrientId": 1090, "nutrientNumber": "304", "unitName": "MG", "value": 138},
        {"nutrientId": 1095, "nutrientNumber": "309", "unitName": "MG", "value": 3.64},
        {"nutrientId": 1165, "nutrientNumber": "404", "unitName": "MG", "value": 0.46},
        {"nutrientId": 1190, "nutrientNumber": "435", "unitName": "UG", "value": 32},
        {"nutrientId": 1103, "nutrientNumber": "317", "unitName": "UG", "value": 28.9},
        {"nutrientId": 1104, "nutrientNumber": "318", "unitName": "IU", "value": 0},
    ],
    "foodMeasures": [
        {"disseminationText": "1 cup", "gramWeight": 81},
        {"disseminationText": "Quantity not specified", "gramWeight": 0},
    ],
}
"""A generic food as the FDC search returns it."""

USDA_BRANDED: dict[str, Any] = {
    "fdcId": 2_000_001,
    "description": "GREEK YOGURT, PLAIN",
    "dataType": "Branded",
    "gtinUpc": "0004023600001234",
    "brandOwner": "Example Dairy",
    "servingSize": 170,
    "servingSizeUnit": "g",
    "householdServingFullText": "1 container",
    "foodNutrients": [
        {"nutrientNumber": "208", "unitName": "KCAL", "value": 59},
        {"nutrientNumber": "203", "unitName": "G", "value": 10.3},
    ],
}


@pytest.fixture
def off_skyr() -> dict[str, Any]:
    """Open Food Facts product."""
    return OFF_SKYR


@pytest.fixture
def off_no_name() -> dict[str, Any]:
    """Open Food Facts product without a name."""
    return OFF_NO_NAME


@pytest.fixture
def usda_oats() -> dict[str, Any]:
    """USDA generic food."""
    return USDA_OATS


@pytest.fixture
def usda_branded() -> dict[str, Any]:
    """USDA branded food with a barcode."""
    return USDA_BRANDED
