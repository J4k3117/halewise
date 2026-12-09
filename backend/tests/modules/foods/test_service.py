# SPDX-License-Identifier: AGPL-3.0-only

import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import respx

from halewise.core.config import ALL_MODULES, Settings
from halewise.core.errors import ConflictError, NotFoundError, ValidationFailedError
from halewise.core.registry import AdapterRegistry, import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, Scope, build_runtime
from halewise.modules.foods.adapters import fake, open_food_facts, usda
from halewise.modules.foods.ports import FoodIn, FoodService, Serving
from halewise.modules.foods.service import FoodServiceImpl


def _unique(prefix: str) -> str:
    return f"{prefix} {uuid.uuid4().hex[:8]}"


async def test_search_caches_source_results_with_stable_ids(db_scope: Scope) -> None:
    service = db_scope.service(FoodService)
    first = await service.search("skyr")
    assert first[0].name == "Skyr, plain"
    assert first[0].source == "fake"
    again = await service.search("Skyr")
    assert again[0].id == first[0].id
    offline = await service.search("skyr", online=False)
    assert first[0].id in [food.id for food in offline]


async def test_custom_foods_win_ties_and_can_be_edited(db_scope: Scope) -> None:
    service = db_scope.service(FoodService)
    name = _unique("Skyr Omas")
    custom = await service.create(
        FoodIn(
            name=name,
            nutrients={"kcal": 80, "protein": 10, "sodium": 400},
            servings=[Serving(label="1 Glas", grams=200)],
        )
    )
    assert custom.source == "custom"
    assert custom.source_id == custom.id
    assert custom.nutrients["salt"] == pytest.approx(1.0)  # derived from sodium
    results = await service.search("skyr")
    names = [food.name for food in results]
    assert names.index(name) < names.index("Skyr, plain")

    updated = await service.update(custom.id, FoodIn(name=name, brand="Oma", nutrients={"kcal": 90}))
    assert updated.brand == "Oma"
    assert updated.nutrients == {"kcal": 90}
    assert updated.servings == []

    await service.delete(custom.id)
    with pytest.raises(NotFoundError):
        await service.get(custom.id)


async def test_cached_foods_are_read_only(db_scope: Scope) -> None:
    service = db_scope.service(FoodService)
    cached = (await service.search("banane"))[0]
    with pytest.raises(ConflictError):
        await service.delete(cached.id)
    with pytest.raises(ConflictError):
        await service.update(cached.id, FoodIn(name="x", nutrients={"kcal": 1}))


async def test_custom_food_validation(db_scope: Scope) -> None:
    service = db_scope.service(FoodService)
    with pytest.raises(ValidationFailedError):
        await service.create(FoodIn(name="Ohne kcal", nutrients={"protein": 3}))
    with pytest.raises(ValidationFailedError):
        await service.create(FoodIn(name="Tippfehler", nutrients={"kcal": 3, "protien": 3}))


async def test_error_details_exist_in_both_languages(db_scope: Scope) -> None:
    service = db_scope.service(FoodService)
    with pytest.raises(ValidationFailedError) as unknown:
        await service.create(FoodIn(name="Tippfehler", nutrients={"kcal": 3, "protien": 3}))
    assert unknown.value.detail == "Unknown nutrients: protien."
    assert unknown.value.detail_in("de") == "Unbekannte Nährstoffe: protien."
    with pytest.raises(NotFoundError) as missing:
        await service.get(str(uuid.uuid4()))
    assert missing.value.detail == "This food does not exist."
    assert missing.value.detail_in("de") == "Dieses Lebensmittel gibt es nicht."


async def test_fake_foods_follow_the_language_and_match_both(db_scope: Scope) -> None:
    service = db_scope.service(FoodService)
    assert (await service.search("Haferflocken"))[0].name == "Rolled oats (wholegrain)"
    db_scope.use_language("de")
    oats = (await service.search("oats"))[0]
    assert oats.name == "Haferflocken (Vollkorn)"
    assert [serving.label for serving in oats.servings] == ["1 Portion", "1 EL"]


async def test_barcode_lookup_uses_sources_then_the_cache(db_scope: Scope) -> None:
    service = db_scope.service(FoodService)
    food = await service.by_barcode("4000000000051")
    assert food.name == "Dark chocolate 70 %"  # a product no German test caches first
    assert (await service.by_barcode("4000000000051")).id == food.id
    with pytest.raises(NotFoundError):
        await service.by_barcode("4000000999990")


async def test_get_and_get_many(db_scope: Scope) -> None:
    service = db_scope.service(FoodService)
    apple = (await service.search("apfel"))[0]
    egg = (await service.search("ei"))[0]
    assert (await service.get(apple.id)).name == "Apple"
    found = await service.get_many([egg.id, "not-a-uuid", str(uuid.uuid4()), apple.id, egg.id])
    assert [food.id for food in found] == [egg.id, apple.id]
    with pytest.raises(NotFoundError):
        await service.get("not-a-uuid")


async def test_empty_query_finds_nothing(db_scope: Scope) -> None:
    assert await db_scope.service(FoodService).search("   ") == []


async def test_like_wildcards_are_literal(db_scope: Scope) -> None:
    assert await db_scope.service(FoodService).search("%", online=False) == []


# Real sources in the dev profile ---------------------------------------------------------------------
@pytest.fixture
async def dev_runtime(make_settings: Callable[..., Settings], database_url: str) -> AsyncIterator[Runtime]:
    registry = AdapterRegistry()
    registry.register("foods.FoodSource", "open_food_facts", open_food_facts.open_food_facts, priority=10)
    registry.register("foods.FoodSource", "usda", usda.usda, priority=5)
    registry.register("foods.FoodSource", "fake", fake.fake)
    settings = make_settings(
        profile="dev", database_url=database_url, modules={"foods": {"usda_api_key": "secret-key"}}
    )
    specs = load_modules(ALL_MODULES)
    import_adapter_modules(specs)
    runtime = build_runtime(settings, specs, adapters=registry)
    try:
        yield runtime
    finally:
        await runtime.aclose()


def _usda_food(fdc_id: int, description: str) -> dict[str, Any]:
    return {
        "fdcId": fdc_id,
        "description": description,
        "foodNutrients": [{"nutrientNumber": "208", "unitName": "KCAL", "value": 52}],
    }


async def test_dev_profile_merges_real_sources_and_survives_a_failing_one(dev_runtime: Runtime) -> None:
    word = f"quinoa{uuid.uuid4().hex[:6]}"
    with respx.mock() as router:
        router.get(open_food_facts.SEARCH_URL).respond(503)
        route = router.get(usda.SEARCH_URL).respond(
            200, json={"foods": [_usda_food(990001, f"{word}, cooked")]}
        )
        async with dev_runtime.sessions() as session:
            scope = Scope(runtime=dev_runtime, session=session)
            results = await scope.service(FoodService).search(word)
            await session.rollback()
    assert [food.source for food in results] == ["usda"]  # no fake in the dev profile
    assert route.calls.last.request.url.params["api_key"] == "secret-key"


async def test_dev_profile_merges_both_sources(dev_runtime: Runtime) -> None:
    word = f"apfel{uuid.uuid4().hex[:6]}"
    product = {"code": "4000000123457", "product_name": f"{word} Bio", "nutriments": {"energy-kcal_100g": 50}}
    with respx.mock() as router:
        router.get(open_food_facts.SEARCH_URL).respond(200, json={"hits": [product]})
        usda_route = router.get(usda.SEARCH_URL).mock(side_effect=httpx.ConnectError("offline"))
        async with dev_runtime.sessions() as session:
            scope = Scope(runtime=dev_runtime, session=session)
            service = FoodServiceImpl(scope)
            assert [food.source for food in await service.search(word)] == ["open_food_facts"]
            usda_route.mock(
                side_effect=None,
                return_value=httpx.Response(200, json={"foods": [_usda_food(990002, f"{word} raw")]}),
            )
            sources = {food.source for food in await service.search(word)}
            await session.rollback()
    assert sources == {"open_food_facts", "usda"}
