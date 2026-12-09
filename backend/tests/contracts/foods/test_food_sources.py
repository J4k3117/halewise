# SPDX-License-Identifier: AGPL-3.0-only

"""Contract of the port ``foods.FoodSource``: every adapter behaves the same (network mocked with respx)."""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
import respx

from halewise.modules.foods.adapters import open_food_facts, usda
from halewise.modules.foods.adapters.fake import FOODS, FakeFoodSource
from halewise.modules.foods.adapters.http import new_client
from halewise.modules.foods.ports import NUTRIENT_CODES, FoodSource, FoodSourceError

UNKNOWN_BARCODE = "4000000999990"
NONSENSE = "xyzzyqwert"


@dataclass
class Case:
    """One adapter under test plus inputs that its (mocked) backend knows."""

    name: str
    source: FoodSource
    query: str
    barcode: str
    breaks: Callable[[], None] | None = None
    """Makes the mocked backend fail (real adapters only)."""


def _off_routes(
    router: respx.MockRouter, product: dict[str, Any], hidden: dict[str, Any]
) -> Callable[[], None]:
    def matches(terms: str) -> list[dict[str, Any]]:
        return [product, hidden] if terms.lower() in str(product["product_name"]).lower() else []

    def search(request: httpx.Request) -> httpx.Response:
        hits = [
            {**item, "brands": [item.get("brands") or ""]}
            for item in matches(request.url.params.get("q", ""))
        ]
        return httpx.Response(200, json={"count": len(hits), "hits": hits})

    def legacy_search(request: httpx.Request) -> httpx.Response:
        products = matches(request.url.params.get("search_terms", ""))
        return httpx.Response(200, json={"count": len(products), "products": products})

    search_route = router.get(open_food_facts.SEARCH_URL).mock(side_effect=search)
    legacy_route = router.get(open_food_facts.LEGACY_SEARCH_URL).mock(side_effect=legacy_search)
    router.get(open_food_facts.PRODUCT_URL.format(barcode=product["code"])).respond(
        200, json={"code": product["code"], "status": 1, "product": product}
    )
    product_route = router.get(open_food_facts.PRODUCT_URL.format(barcode=UNKNOWN_BARCODE)).respond(
        404, json={"code": UNKNOWN_BARCODE, "status": 0, "status_verbose": "product not found"}
    )

    def breaks() -> None:
        search_route.mock(return_value=httpx.Response(503, text="maintenance"))
        legacy_route.mock(return_value=httpx.Response(503, text="maintenance"))
        product_route.mock(side_effect=httpx.ConnectError("offline"))

    return breaks


def _usda_routes(
    router: respx.MockRouter, generic: dict[str, Any], branded: dict[str, Any]
) -> Callable[[], None]:
    def search(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if params.get("dataType") == "Branded":
            foods = [branded] if params.get("query", "").lstrip("0") in branded["gtinUpc"] else []
        else:
            foods = [generic] if params.get("query", "").lower() in generic["description"].lower() else []
        return httpx.Response(200, json={"totalHits": len(foods), "foods": foods})

    route = router.get(usda.SEARCH_URL).mock(side_effect=search)

    def breaks() -> None:
        route.mock(return_value=httpx.Response(500, json={"error": "boom"}))

    return breaks


@pytest.fixture(params=["fake", "open_food_facts", "usda"])
async def case(
    request: pytest.FixtureRequest,
    off_skyr: dict[str, Any],
    off_no_name: dict[str, Any],
    usda_oats: dict[str, Any],
    usda_branded: dict[str, Any],
) -> AsyncIterator[Case]:
    name: str = request.param
    if name == "fake":
        known = next(food for food in FOODS if food.barcode)
        yield Case(name, FakeFoodSource(), "skyr", known.barcode or "")
        return
    async with new_client() as client:
        with respx.mock(assert_all_called=False) as router:
            if name == "open_food_facts":
                breaks = _off_routes(router, off_skyr, off_no_name)
                yield Case(
                    name, open_food_facts.OpenFoodFactsSource(client), "skyr", off_skyr["code"], breaks
                )
            else:
                breaks = _usda_routes(router, usda_oats, usda_branded)
                barcode = usda_branded["gtinUpc"].lstrip("0")
                yield Case(name, usda.UsdaSource(client, "test-key"), "oats", barcode, breaks)


async def test_search_returns_foods_with_the_shared_nutrient_schema(case: Case) -> None:
    foods = await case.source.search(case.query, 10)
    assert foods
    for food in foods:
        assert food.source == case.name
        assert food.name
        assert food.source_id
        assert "kcal" in food.nutrients
        assert set(food.nutrients) <= NUTRIENT_CODES
        assert all(value >= 0 for value in food.nutrients.values())
        assert all(serving.grams > 0 for serving in food.servings)


async def test_search_without_match_is_empty(case: Case) -> None:
    assert await case.source.search(NONSENSE, 10) == []


async def test_search_respects_the_limit(case: Case) -> None:
    assert len(await case.source.search(case.query, 1)) <= 1


async def test_barcode_lookup_finds_the_product(case: Case) -> None:
    food = await case.source.by_barcode(case.barcode)
    assert food is not None
    assert food.barcode is not None
    assert food.barcode.lstrip("0") == case.barcode.lstrip("0")
    assert "kcal" in food.nutrients


async def test_unknown_barcode_is_none(case: Case) -> None:
    assert await case.source.by_barcode(UNKNOWN_BARCODE) is None


async def test_backend_errors_raise_food_source_error(case: Case) -> None:
    if case.breaks is None:
        pytest.skip("the fake has no backend")
    case.breaks()
    with pytest.raises(FoodSourceError):
        await case.source.search(case.query, 10)
    with pytest.raises(FoodSourceError):
        await case.source.by_barcode(UNKNOWN_BARCODE)


async def test_off_falls_back_to_the_legacy_search_when_the_service_fails(off_skyr: dict[str, Any]) -> None:
    async with respx.mock(assert_all_called=False) as router, httpx.AsyncClient() as client:
        router.get(open_food_facts.SEARCH_URL).respond(503, text="maintenance")
        router.get(open_food_facts.LEGACY_SEARCH_URL).respond(200, json={"count": 1, "products": [off_skyr]})
        foods = await open_food_facts.OpenFoodFactsSource(client).search("skyr")
    assert [food.source_id for food in foods] == [off_skyr["code"]]
