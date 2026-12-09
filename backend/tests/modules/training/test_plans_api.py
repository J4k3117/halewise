# SPDX-License-Identifier: AGPL-3.0-only

import uuid

import pytest
from httpx import AsyncClient

CSRF = {"X-Halewise": "1"}


async def find(client: AsyncClient, name: str) -> dict[str, object]:
    found = (await client.get("/api/exercises", params={"q": name})).json()
    return next(item for item in found if item["name"] == name)


async def test_plan_routine_and_exercise_flow(client: AsyncClient) -> None:
    created = await client.post("/api/training/plans", json={"name": "4er-Split", "active": True})
    assert created.status_code == 201
    plan = created.json()
    assert plan["active"] is True
    assert plan["routines"] == []
    assert plan["nextRoutineId"] is None

    active = (await client.get("/api/training/plans/active")).json()
    assert active["id"] == plan["id"]

    lat = await find(client, "Lat Pulldown")
    routine = (
        await client.post(
            f"/api/training/plans/{plan['id']}/routines",
            json={
                "name": "Oberkörper A",
                "exercises": [{"exerciseId": lat["id"], "repMin": 8, "repMax": 10}],
            },
        )
    ).json()
    assert routine["exercises"][0]["exerciseName"] == "Lat Pulldown"
    assert routine["exercises"][0]["targetSets"] == 3

    second = (
        await client.post(f"/api/training/plans/{plan['id']}/routines", json={"name": "Unterkörper A"})
    ).json()
    squat = await find(client, "Squat")
    item = await client.post(
        f"/api/training/routines/{second['id']}/exercises",
        json={"exerciseId": squat["id"], "targetSets": 5, "repMin": 5, "repMax": 5, "restS": 180},
    )
    assert item.status_code == 201
    entry = item.json()

    patched = await client.patch(f"/api/training/routine-exercises/{entry['id']}", json={"targetSets": 4})
    assert patched.json()["targetSets"] == 4
    assert patched.json()["restS"] == 180

    renamed = await client.patch(f"/api/training/routines/{second['id']}", json={"name": "Beine A"})
    assert renamed.json()["name"] == "Beine A"

    order = await client.put(
        f"/api/training/plans/{plan['id']}/routine-order", json={"ids": [second["id"], routine["id"]]}
    )
    assert [item["name"] for item in order.json()["routines"]] == ["Beine A", "Oberkörper A"]
    assert order.json()["nextRoutineId"] == second["id"]

    recent = (await client.get("/api/training/recent-exercises")).json()
    # the test database is shared: only the order of what this test used is certain
    assert recent.index(squat["id"]) < recent.index(lat["id"])

    removed = await client.delete(f"/api/training/routine-exercises/{entry['id']}", headers=CSRF)
    assert removed.status_code == 204
    deleted = await client.delete(f"/api/training/routines/{second['id']}", headers=CSRF)
    assert deleted.status_code == 204
    gone = await client.get(f"/api/training/routines/{second['id']}")
    assert gone.status_code == 404
    deleted_plan = await client.delete(f"/api/training/plans/{plan['id']}", headers=CSRF)
    assert deleted_plan.status_code == 204


async def test_invalid_rep_range_is_rejected(client: AsyncClient) -> None:
    plan = (await client.post("/api/training/plans", json={"name": "Range"})).json()
    routine = (await client.post(f"/api/training/plans/{plan['id']}/routines", json={"name": "A"})).json()
    lat = await find(client, "Lat Pulldown")
    response = await client.post(
        f"/api/training/routines/{routine['id']}/exercises",
        json={"exerciseId": lat["id"], "repMin": 12, "repMax": 8},
    )
    assert response.status_code == 422


async def test_delete_plan_needs_csrf_header(client: AsyncClient) -> None:
    response = await client.delete("/api/training/plans/0198a6f0-0000-7000-8000-000000000001")
    assert response.status_code == 403


async def test_errors_are_english_by_default(client: AsyncClient) -> None:
    missing = await client.get(f"/api/training/routines/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "This routine does not exist."


@pytest.mark.usefixtures("german")
async def test_errors_and_names_in_german(client: AsyncClient) -> None:
    missing = await client.get(f"/api/training/plans/{uuid.uuid4()}")
    assert missing.json()["detail"] == "Diesen Trainingsplan gibt es nicht."
    plan = (await client.post("/api/training/plans", json={"name": "Deutsch"})).json()
    lat = await find(client, "Latziehen")
    routine = (
        await client.post(
            f"/api/training/plans/{plan['id']}/routines",
            json={"name": "A", "exercises": [{"exerciseId": lat["id"]}]},
        )
    ).json()
    assert routine["exercises"][0]["exerciseName"] == "Latziehen"
    entry = routine["exercises"][0]["id"]
    invalid = await client.patch(f"/api/training/routine-exercises/{entry}", json={"repMin": 12, "repMax": 8})
    assert invalid.json()["detail"] == "Der Wiederholungsbereich ist ungültig (max. kleiner als min.)."
    await client.delete(f"/api/training/plans/{plan['id']}", headers=CSRF)
