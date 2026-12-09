# SPDX-License-Identifier: AGPL-3.0-only

from datetime import date, timedelta

import pytest
from httpx import AsyncClient

CSRF = {"X-Halewise": "1"}


async def _food_id(client: AsyncClient, query: str) -> str:
    return (await client.get("/api/foods/search", params={"q": query})).json()[0]["id"]


async def test_diary_flow(client: AsyncClient, today: date) -> None:
    skyr = await _food_id(client, "skyr")
    created = await client.post(
        "/api/nutrition/entries",
        json={
            "foodId": skyr,
            "day": today.isoformat(),
            "meal": "breakfast",
            "servings": 1,
            "servingLabel": "1 pot",
        },
    )
    assert created.status_code == 201
    entry = created.json()
    assert entry["amountG"] == 150
    assert entry["nutrients"]["kcal"] == 97.5

    day = (await client.get(f"/api/nutrition/days/{today.isoformat()}")).json()
    assert day["meals"][0]["entries"][0]["id"] == entry["id"]
    assert day["totals"]["protein"] == 16.5
    assert set(day["remaining"]) == {"kcal", "protein", "fat", "carbs"}

    patched = await client.patch(
        f"/api/nutrition/entries/{entry['id']}", json={"amountG": 75, "meal": "snack"}
    )
    assert patched.status_code == 200
    assert patched.json()["nutrients"]["kcal"] == 48.75
    assert patched.json()["meal"] == "snack"

    copied = await client.post(
        "/api/nutrition/days/copy",
        json={"sourceDay": today.isoformat(), "targetDay": (today + timedelta(days=1)).isoformat()},
    )
    assert copied.status_code == 201
    assert [item["foodName"] for item in copied.json()] == ["Skyr, plain"]

    recent = (await client.get("/api/nutrition/foods/recent", params={"limit": 50})).json()
    assert skyr in [usage["food"]["id"] for usage in recent]
    frequent = await client.get("/api/nutrition/foods/frequent", params={"days": 365})
    assert frequent.status_code == 200

    assert (await client.delete(f"/api/nutrition/entries/{entry['id']}", headers=CSRF)).status_code == 204
    assert (await client.delete(f"/api/nutrition/entries/{entry['id']}", headers=CSRF)).status_code == 404
    for item in copied.json():
        await client.delete(f"/api/nutrition/entries/{item['id']}", headers=CSRF)


async def test_entry_needs_one_amount(client: AsyncClient) -> None:
    skyr = await _food_id(client, "skyr")
    response = await client.post(
        "/api/nutrition/entries", json={"foodId": skyr, "amountG": 10, "servings": 1}
    )
    assert response.status_code == 422
    response = await client.post("/api/nutrition/entries", json={"foodId": skyr})
    assert response.status_code == 422


async def test_unknown_food_or_entry(client: AsyncClient) -> None:
    missing = "00000000-0000-7000-8000-000000000000"
    response = await client.post("/api/nutrition/entries", json={"foodId": missing, "amountG": 10})
    assert response.status_code == 404
    assert response.json()["detail"] == "This food does not exist."
    entry = await client.patch(f"/api/nutrition/entries/{missing}", json={"meal": "lunch"})
    assert entry.status_code == 404
    assert entry.json()["detail"] == "This entry does not exist."


@pytest.mark.usefixtures("german")
async def test_errors_in_german(client: AsyncClient) -> None:
    missing = "00000000-0000-7000-8000-000000000000"
    entry = await client.patch(f"/api/nutrition/entries/{missing}", json={"meal": "lunch"})
    assert entry.json()["detail"] == "Diesen Eintrag gibt es nicht."
    days = await client.get("/api/nutrition/days", params={"from": "2040-01-02", "to": "2040-01-01"})
    assert days.json()["detail"] == "Das Ende des Zeitraums liegt vor dem Anfang."


async def test_budget(client: AsyncClient) -> None:
    before = (await client.get("/api/nutrition/budget")).json()
    assert set(before) == {"kcal", "protein", "fat", "carbs"}
    updated = await client.put("/api/nutrition/budget", json={"kcal": 2400})
    assert updated.status_code == 200
    assert updated.json() == {**before, "kcal": 2400}
    assert (await client.put("/api/nutrition/budget", json={"kcal": -1})).status_code == 422
    restored = await client.put("/api/nutrition/budget", json=before)
    assert restored.json() == before


async def test_invalid_day(client: AsyncClient) -> None:
    assert (await client.get("/api/nutrition/days/gestern")).status_code == 422


async def test_meals_over_http(client: AsyncClient) -> None:
    food = (
        await client.post("/api/foods", json={"name": "Mahlzeit-API-Zutat", "nutrients": {"kcal": 370}})
    ).json()
    created = await client.post(
        "/api/nutrition/meals", json={"name": "API-Oats", "items": [{"foodId": food["id"], "amountG": 50}]}
    )
    assert created.status_code == 201
    meal = created.json()
    assert meal["totalG"] == 50
    logged = await client.post(
        f"/api/nutrition/meals/{meal['id']}/log", json={"portions": 2, "meal": "breakfast"}
    )
    assert logged.status_code == 201
    entry = logged.json()
    assert entry["ingredients"][0]["amountG"] == 100
    exploded = await client.post(f"/api/nutrition/entries/{entry['id']}/explode", headers=CSRF)
    assert exploded.status_code == 200
    assert exploded.json()[0]["foodId"] == food["id"]
    for item in exploded.json():
        await client.delete(f"/api/nutrition/entries/{item['id']}", headers=CSRF)
    assert (await client.delete(f"/api/nutrition/meals/{meal['id']}", headers=CSRF)).status_code == 204
