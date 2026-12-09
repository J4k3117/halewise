# SPDX-License-Identifier: AGPL-3.0-only

import uuid

import pytest
from httpx import AsyncClient

CSRF = {"X-Halewise": "1"}


async def test_muscle_groups_in_display_order(client: AsyncClient) -> None:
    response = await client.get("/api/exercises/muscle-groups")
    groups = response.json()
    assert groups[0] == {"id": "chest", "label": "Chest", "region": "chest", "regionLabel": "Chest"}
    assert [group["label"] for group in groups][-1] == "Abs"
    assert len(groups) == 16
    adductors = next(group for group in groups if group["id"] == "adductors")
    assert (adductors["label"], adductors["regionLabel"]) == ("Adductors", "Legs")


@pytest.mark.usefixtures("german")
async def test_muscle_groups_in_german(client: AsyncClient) -> None:
    groups = (await client.get("/api/exercises/muscle-groups")).json()
    assert groups[0] == {"id": "chest", "label": "Brust", "region": "chest", "regionLabel": "Brust"}
    assert [group["label"] for group in groups][-1] == "Bauch"
    adductors = next(group for group in groups if group["id"] == "adductors")
    assert (adductors["label"], adductors["regionLabel"]) == ("Adduktoren", "Beine")


async def test_library_is_seeded_at_startup_and_searchable(client: AsyncClient) -> None:
    by_group = await client.get("/api/exercises", params={"group": "back"})
    assert "Lat Pulldown" in [item["name"] for item in by_group.json()]

    search = await client.get("/api/exercises", params={"q": "rumaenisches", "limit": 5})
    first = search.json()[0]
    assert first["name"] == "Romanian Deadlift"
    assert first["custom"] is False

    by_ids = await client.get("/api/exercises", params=[("ids", first["id"])])
    assert [item["id"] for item in by_ids.json()] == [first["id"]]

    one = await client.get(f"/api/exercises/{first['id']}")
    assert one.json()["primaryGroup"] == "hamstrings"


async def test_create_rename_delete_custom_exercise(client: AsyncClient) -> None:
    name = f"Meadows Rudern {uuid.uuid4().hex[:6]}"
    created = await client.post(
        "/api/exercises", json={"name": name, "primaryGroup": "back", "equipment": "barbell"}
    )
    assert created.status_code == 201
    exercise = created.json()
    assert exercise["custom"] is True
    assert exercise["kind"] == "weight_reps"

    duplicate = await client.post("/api/exercises", json={"name": name.upper(), "primaryGroup": "back"})
    assert duplicate.status_code == 409

    renamed = await client.patch(f"/api/exercises/{exercise['id']}", json={"name": name + " B"})
    assert renamed.json()["name"] == name + " B"

    deleted = await client.delete(f"/api/exercises/{exercise['id']}", headers=CSRF)
    assert deleted.status_code == 204
    gone = await client.get(f"/api/exercises/{exercise['id']}")
    assert gone.status_code == 404


async def test_built_in_exercise_cannot_be_deleted(client: AsyncClient) -> None:
    found = (await client.get("/api/exercises", params={"q": "Bankdrücken", "limit": 1})).json()[0]
    assert found["name"] == "Bench Press"
    response = await client.delete(f"/api/exercises/{found['id']}", headers=CSRF)
    assert response.status_code == 422
    assert response.json()["detail"] == "Built-in exercises cannot be deleted."


@pytest.mark.usefixtures("german")
async def test_library_and_errors_in_german(client: AsyncClient) -> None:
    found = (await client.get("/api/exercises", params={"q": "bench press", "limit": 1})).json()[0]
    assert found["name"] == "Bankdrücken"
    response = await client.delete(f"/api/exercises/{found['id']}", headers=CSRF)
    assert response.json()["detail"] == "Mitgelieferte Übungen können nicht gelöscht werden."
    missing = await client.get(f"/api/exercises/{uuid.uuid4()}")
    assert missing.json()["detail"] == "Diese Übung gibt es nicht."


async def test_unknown_muscle_group_is_rejected(client: AsyncClient) -> None:
    response = await client.post("/api/exercises", json={"name": "Foo", "primaryGroup": "neck"})
    assert response.status_code == 422
