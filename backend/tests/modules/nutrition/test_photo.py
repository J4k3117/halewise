# SPDX-License-Identifier: AGPL-3.0-only

"""Meal photos: estimate a dish with the (fake) language model, refine it, estimate single ingredients."""

import base64
import uuid
from typing import Any

import pytest
from httpx import AsyncClient

from halewise.core.errors import UnavailableError, ValidationFailedError
from halewise.core.runtime import Scope
from halewise.modules.foods.ports import Food, FoodIn, FoodService
from halewise.modules.llm.adapters.fake import FakeReply, scripted
from halewise.modules.llm.ports import LLM, LLMUnavailable
from halewise.modules.nutrition.photo import (
    DEMO_NAME,
    ESTIMATE_FAILED,
    SYSTEM_ESTIMATE,
    MealPhotoServiceImpl,
    component_prompt,
    demo_estimate,
    estimate_prompt,
    is_match,
    refine_prompt,
)
from halewise.modules.nutrition.ports import (
    ComponentEstimateIn,
    MealPhotoService,
    PhotoComponentIn,
    PhotoEstimateIn,
    PhotoRefineIn,
)

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32).decode()
"""Smallest image the media check accepts (PNG magic bytes)."""


def _item(name: str, grams: float, kcal: float, confidence: str = "medium") -> dict[str, Any]:
    return {
        "name": name,
        "grams": grams,
        "kcal": kcal,
        "protein": 1,
        "fat": 2,
        "carbs": 3,
        "confidence": confidence,
    }


async def _cream(scope: Scope) -> Food:
    """A stored food with a unique name (other tests share the database)."""
    tag = uuid.uuid4().hex[:6]
    return await scope.service(FoodService).create(
        FoodIn(name=f"Buttercreme {tag}", nutrients={"kcal": 500, "protein": 2, "fat": 45, "carbs": 25})
    )


def test_is_match_needs_whole_words() -> None:
    food = Food(
        id="1", source="custom", source_id="1", name="Frischkäse Doppelrahmstufe", nutrients={"kcal": 1}
    )
    assert is_match("Frischkäse", food)
    assert is_match("frischkäse doppelrahmstufe", food)
    assert not is_match("Käse", food)
    assert not is_match("Frischkäsecreme", food)
    assert not is_match("Frischkäse", food.model_copy(update={"nutrients": {}}))


async def test_demo_estimate_is_an_example_in_the_users_language(client: AsyncClient) -> None:
    response = await client.post("/api/nutrition/photo/estimate", json={"image": PNG})
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == DEMO_NAME.en == "Slice of strawberry cake"
    assert [item["name"] for item in body["components"]] == [
        "Sponge base",
        "Cream cheese frosting",
        "Strawberries",
    ]
    assert body["note"] == "Demo: example estimate without a real language model."
    assert body["totals"]["kcal"] == 338
    assert body["model"].startswith("fake:")
    assert all(item["foodId"] is None for item in body["components"])


@pytest.mark.usefixtures("german")
async def test_demo_estimate_is_a_german_example(client: AsyncClient) -> None:
    body = (await client.post("/api/nutrition/photo/estimate", json={"image": PNG})).json()
    assert body["name"] == "Stück Erdbeertorte"
    assert [item["name"] for item in body["components"]] == ["Biskuitboden", "Frischkäsecreme", "Erdbeeren"]
    assert body["note"] == "Demo: Beispielschätzung ohne echtes Sprachmodell."
    assert body["totals"]["kcal"] == 338


def test_demo_example_has_the_same_values_in_both_languages() -> None:
    english, german = demo_estimate("en", "fake:x"), demo_estimate("de", "fake:x")
    assert english.totals == german.totals
    assert [item.amount_g for item in english.components] == [item.amount_g for item in german.components]
    assert (english.name, german.name) == ("Slice of strawberry cake", "Stück Erdbeertorte")


def test_prompts_exist_in_both_languages() -> None:
    assert estimate_prompt(" Buttercreme ", "en") == "Estimate this meal.\nHint from the person: Buttercreme"
    assert estimate_prompt(None, "de") == "Schätze diese Mahlzeit."
    assert estimate_prompt("Torte", "de") == "Schätze diese Mahlzeit.\nHinweis der Person: Torte"
    component = PhotoComponentIn(
        name="Biskuitboden", amount_g=60, nutrients={"kcal": 175, "protein": 4.5, "fat": 3, "carbs": 32}
    )
    refine = PhotoRefineIn(name=None, components=[component], hint=None)
    assert refine_prompt(refine, "en") == (
        "Dish: (no name)\nComponents:\n- Biskuitboden: 60 g, 175 kcal, P 4.5 g, F 3 g, C 32 g\n"
        "No hint: check the estimate once more."
    )
    assert refine_prompt(refine.model_copy(update={"name": "Torte", "hint": "mehr"}), "de") == (
        "Gericht: Torte\nBestandteile:\n- Biskuitboden: 60 g, 175 kcal, P 4.5 g, F 3 g, K 32 g\n"
        "Hinweis der Person: mehr"
    )
    assert component_prompt(ComponentEstimateIn(text="olive oil", amount_g=5), "en") == (
        "Ingredient: olive oil\nAmount: 5 g"
    )
    assert component_prompt(ComponentEstimateIn(text="Olivenöl"), "de") == "Zutat: Olivenöl"
    assert "Names in English" in SYSTEM_ESTIMATE.en
    assert "Namen auf Deutsch" in SYSTEM_ESTIMATE.de


async def test_the_model_is_asked_in_the_users_language(
    scope: Scope, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm_type = type(scope.service(LLM))
    original = llm_type.complete_json
    asked: list[tuple[str, str]] = []

    async def complete_json(self: Any, system: str, messages: list[Any], *args: Any, **kwargs: Any) -> Any:
        asked.append((system, messages[-1].content))
        return await original(self, system, messages, *args, **kwargs)

    monkeypatch.setattr(llm_type, "complete_json", complete_json)
    english = await scope.service(MealPhotoService).estimate(PhotoEstimateIn(image=PNG))
    scope.use_language("de")
    german = await scope.service(MealPhotoService).estimate(PhotoEstimateIn(image=PNG, hint="Torte"))
    assert asked == [
        (SYSTEM_ESTIMATE.en, "Estimate this meal."),
        (SYSTEM_ESTIMATE.de, "Schätze diese Mahlzeit.\nHinweis der Person: Torte"),
    ]
    assert (english.name, german.name) == (DEMO_NAME.en, DEMO_NAME.de)


async def test_estimate_matches_stored_foods(scope: Scope) -> None:
    cream = await _cream(scope)
    reply = {
        "dish": "Torte",
        "components": [_item(cream.name, 40, 999, "low"), _item("Mürbeteig xyz", 70, 300)],
    }
    with scripted(FakeReply(data=reply)):
        estimate = await scope.service(MealPhotoService).estimate(
            PhotoEstimateIn(image=PNG, hint="Buttercreme")
        )
    matched, estimated = estimate.components
    assert matched.food_id == cream.id
    assert matched.amount_g == 40
    assert matched.nutrients["kcal"] == 200  # database values, not the model's 999
    assert matched.confidence == "low"
    assert estimated.food_id is None
    assert estimated.nutrients == {"kcal": 300, "protein": 1, "fat": 2, "carbs": 3}
    assert estimate.totals["kcal"] == 500
    assert estimate.name == "Torte"


async def test_estimate_without_food_is_an_error(scope: Scope, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(MealPhotoServiceImpl, "_is_fake", staticmethod(lambda model: False))
    with (
        scripted(FakeReply(data={"dish": "", "components": [], "note": "Das ist ein Hund."})),
        pytest.raises(ValidationFailedError, match="Hund"),
    ):
        await scope.service(MealPhotoService).estimate(PhotoEstimateIn(image=PNG))
    with (
        scripted(FakeReply(data={"dish": "", "components": []})),
        pytest.raises(ValidationFailedError) as caught,
    ):
        await scope.service(MealPhotoService).estimate(PhotoEstimateIn(image=PNG))
    assert caught.value.detail == "No food could be seen in the photo."
    assert caught.value.detail_in("de") == "Auf dem Foto war kein Essen zu erkennen."


async def test_estimate_without_a_dish_name(scope: Scope) -> None:
    reply = {"dish": "", "components": [_item("Teig xyz", 70, 300), _item("Creme xyz", 30, 100)]}
    with scripted(FakeReply(data=reply)):
        english = await scope.service(MealPhotoService).estimate(PhotoEstimateIn(image=PNG))
    scope.use_language("de")
    with scripted(FakeReply(data=reply)):
        german = await scope.service(MealPhotoService).estimate(PhotoEstimateIn(image=PNG))
    assert (english.name, german.name) == ("Meal", "Mahlzeit")


async def test_refine_keeps_unchanged_components(scope: Scope) -> None:
    cream = await _cream(scope)
    current = [
        PhotoComponentIn(name=cream.name, amount_g=40, nutrients={"kcal": 200, "fat": 18}, food_id=cream.id),
        PhotoComponentIn(name="Biskuit", amount_g=60, nutrients={"kcal": 180}),
    ]
    reply = {"dish": "Buttercremetorte", "components": [_item(cream.name, 80, 1), _item("Erdbeeren", 30, 10)]}
    with scripted(FakeReply(data=reply)):
        estimate = await scope.service(MealPhotoService).refine(
            PhotoRefineIn(
                name="Torte", components=current, hint="Doppelt so viel Creme, kein Biskuit, Erdbeeren"
            )
        )
    kept, added = estimate.components
    assert kept.food_id == cream.id
    assert kept.nutrients == {"kcal": 400, "fat": 36}  # scaled from what the user had, not the model's 1 kcal
    assert added.name == "Erdbeeren"
    assert added.food_id is None
    assert estimate.name == "Buttercremetorte"


async def test_demo_refine_keeps_the_components(client: AsyncClient) -> None:
    components = [{"name": "Biskuit", "amountG": 50, "nutrients": {"kcal": 150}}]
    response = await client.post(
        "/api/nutrition/photo/refine", json={"name": "Torte", "components": components, "hint": "mehr"}
    )
    assert response.status_code == 200
    assert response.json()["components"][0]["nutrients"] == {"kcal": 150}
    assert response.json()["totals"]["kcal"] == 150


async def test_component_estimate_keeps_given_grams(scope: Scope) -> None:
    reply = _item("Olivenöl", 10, 90)
    with scripted(FakeReply(data=reply)):
        component = await scope.service(MealPhotoService).estimate_component(
            ComponentEstimateIn(text="Olivenöl", amount_g=5)
        )
    assert component.name == "Olivenöl"
    assert component.amount_g == 5
    assert component.nutrients["kcal"] == 45


async def test_demo_component_estimate(client: AsyncClient) -> None:
    response = await client.post("/api/nutrition/photo/component", json={"text": "Nüsse"})
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Nüsse"
    assert body["amountG"] == 100
    assert body["nutrients"]["kcal"] > 0


async def test_invalid_image_is_rejected(client: AsyncClient) -> None:
    response = await client.post(
        "/api/nutrition/photo/estimate", json={"image": "data:text/plain;base64,aGFsbG8="}
    )
    assert response.status_code == 422


async def test_no_model_and_invalid_answers(client: AsyncClient, scope: Scope) -> None:
    with scripted(FakeReply(unavailable="Kein Modell.")):
        response = await client.post("/api/nutrition/photo/estimate", json={"image": PNG})
    assert response.status_code == 503
    assert response.json()["code"] == "llm_unavailable"

    with (
        scripted(FakeReply(text="kein JSON"), FakeReply(text="immer noch nicht")),
        pytest.raises(UnavailableError) as caught,
    ):
        await scope.service(MealPhotoService).estimate(PhotoEstimateIn(image=PNG))
    assert caught.value.error_code == ESTIMATE_FAILED
    assert caught.value.detail == "The AI did not give a usable estimate. Please try again."
    assert (
        caught.value.detail_in("de")
        == "Die KI hat keine brauchbare Schätzung geliefert. Versuch es noch einmal."
    )
    assert not isinstance(caught.value, LLMUnavailable)


async def test_photo_estimate_is_logged_as_one_entry(client: AsyncClient) -> None:
    estimate = (await client.post("/api/nutrition/photo/estimate", json={"image": PNG})).json()
    ingredients = [
        {"name": item["name"], "amountG": item["amountG"], "nutrients": item["nutrients"]}
        for item in estimate["components"]
    ]
    created = await client.post(
        "/api/nutrition/entries/composite",
        json={"name": estimate["name"], "meal": "snack", "day": "2041-03-03", "ingredients": ingredients},
    )
    assert created.status_code == 201
    entry = created.json()
    assert entry["estimated"] is True
    assert entry["nutrients"]["kcal"] == 338
    assert len(entry["ingredients"]) == 3
    await client.delete(f"/api/nutrition/entries/{entry['id']}", headers={"X-Halewise": "1"})
