# SPDX-License-Identifier: AGPL-3.0-only

import uuid

import pytest
from httpx import AsyncClient

CSRF = {"X-Halewise": "1"}


async def test_nutrient_vocabulary(client: AsyncClient) -> None:
    response = await client.get("/api/foods/nutrients")
    assert response.status_code == 200
    by_code = {item["code"]: item for item in response.json()}
    assert len(by_code) >= 30
    assert by_code["vitamin_c"] == {
        "code": "vitamin_c",
        "label": "Vitamin C",
        "unit": "mg",
        "group": "vitamin",
        "reference": 110,
        "upperLimit": False,
    }
    assert by_code["salt"]["upperLimit"] is True
    assert (by_code["fat"]["label"], by_code["iron"]["label"]) == ("Fat", "Iron")


@pytest.mark.usefixtures("german")
async def test_nutrient_names_follow_the_language(client: AsyncClient) -> None:
    by_code = {item["code"]: item for item in (await client.get("/api/foods/nutrients")).json()}
    assert (by_code["fat"]["label"], by_code["iron"]["label"]) == ("Fett", "Eisen")


async def test_search_and_get(client: AsyncClient) -> None:
    response = await client.get("/api/foods/search", params={"q": "haferflocken", "limit": 5})
    assert response.status_code == 200
    food = response.json()[0]
    assert food["name"] == "Rolled oats (wholegrain)"
    assert food["sourceId"] == "haferflocken"
    assert food["nutrients"]["kcal"] == 372
    assert food["servings"][0] == {"label": "1 portion", "grams": 50}

    fetched = await client.get(f"/api/foods/{food['id']}")
    assert fetched.json() == food


async def test_search_needs_a_query(client: AsyncClient) -> None:
    assert (await client.get("/api/foods/search")).status_code == 422


async def test_barcode(client: AsyncClient) -> None:
    found = await client.get("/api/foods/barcode/4000000000044")
    assert found.status_code == 200
    assert found.json()["name"] == "Whey protein vanilla"
    missing = await client.get("/api/foods/barcode/4000000999990")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "No food was found for the barcode 4000000999990."
    assert (await client.get("/api/foods/barcode/abc")).status_code == 422


@pytest.mark.usefixtures("german")
async def test_fake_foods_and_errors_in_german(client: AsyncClient) -> None:
    found = await client.get("/api/foods/search", params={"q": "oats", "limit": 5})
    food = found.json()[0]
    assert (food["name"], food["servings"][0]["label"]) == ("Haferflocken (Vollkorn)", "1 Portion")
    missing = await client.get("/api/foods/barcode/4000000999990")
    assert missing.json()["detail"] == "Zum Barcode 4000000999990 wurde kein Lebensmittel gefunden."
    cached = await client.delete(f"/api/foods/{food['id']}", headers=CSRF)
    assert cached.json()["detail"] == "Nur eigene Lebensmittel lassen sich ändern oder löschen."


async def test_custom_food_lifecycle(client: AsyncClient) -> None:
    name = f"Proteinpfannkuchen {uuid.uuid4().hex[:6]}"
    created = await client.post(
        "/api/foods",
        json={
            "name": name,
            "nutrients": {"kcal": 180, "protein": 20, "carbs": 15, "fat": 4},
            "servings": [{"label": "1 Pfannkuchen", "grams": 80}],
        },
    )
    assert created.status_code == 201
    food = created.json()
    assert food["source"] == "custom"

    found = await client.get("/api/foods/search", params={"q": name, "online": "false"})
    assert [item["id"] for item in found.json()] == [food["id"]]

    updated = await client.put(f"/api/foods/{food['id']}", json={"name": name, "nutrients": {"kcal": 170}})
    assert updated.status_code == 200
    assert updated.json()["nutrients"] == {"kcal": 170}

    assert (await client.delete(f"/api/foods/{food['id']}", headers=CSRF)).status_code == 204
    assert (await client.get(f"/api/foods/{food['id']}")).status_code == 404


async def test_cached_food_cannot_be_deleted(client: AsyncClient) -> None:
    food = (await client.get("/api/foods/search", params={"q": "apfel"})).json()[0]
    response = await client.delete(f"/api/foods/{food['id']}", headers=CSRF)
    assert response.status_code == 409
    assert response.json()["detail"] == "Only your own foods can be changed or deleted."


async def test_invalid_custom_food(client: AsyncClient) -> None:
    response = await client.post("/api/foods", json={"name": "x", "nutrients": {"protein": 1}})
    assert response.status_code == 422
    response = await client.post("/api/foods", json={"name": "x", "nutrients": {"kcal": 1}, "barcode": "12"})
    assert response.status_code == 422
