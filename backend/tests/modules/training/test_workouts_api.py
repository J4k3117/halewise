# SPDX-License-Identifier: AGPL-3.0-only

import uuid

from httpx import AsyncClient

CSRF = {"X-Halewise": "1"}


async def test_workout_flow_over_http(client: AsyncClient) -> None:
    exercise = (
        await client.post(
            "/api/exercises",
            json={"name": f"Hackenschmidt eng {uuid.uuid4().hex[:6]}", "primaryGroup": "quads"},
        )
    ).json()
    plan = (await client.post("/api/training/plans", json={"name": "Beine", "active": True})).json()
    routine = (
        await client.post(
            f"/api/training/plans/{plan['id']}/routines",
            json={
                "name": "Beine A",
                "exercises": [{"exerciseId": exercise["id"], "targetSets": 2, "repMin": 10}],
            },
        )
    ).json()

    started = await client.post("/api/training/workouts", json={"routineId": routine["id"]})
    assert started.status_code == 201
    workout = started.json()
    block = workout["exercises"][0]
    assert block["exerciseName"] == exercise["name"]
    assert [(s["weightKg"], s["reps"]) for s in block["sets"]] == [(0.0, 10), (0.0, 10)]

    set_id = block["sets"][0]["id"]
    patched = await client.patch(f"/api/training/sets/{set_id}", json={"weightKg": 100, "done": True})
    assert patched.json()["weightKg"] == 100
    assert patched.json()["done"] is True

    added = await client.post(
        f"/api/training/workouts/{workout['id']}/sets", json={"exerciseId": exercise["id"], "warmup": True}
    )
    assert added.status_code == 201
    assert added.json()["setIndex"] == 2
    removed = await client.delete(f"/api/training/sets/{added.json()['id']}", headers=CSRF)
    assert removed.status_code == 204

    open_now = (await client.get("/api/training/workouts/open")).json()
    assert open_now is not None

    finished = await client.post(f"/api/training/workouts/{workout['id']}/finish", headers=CSRF)
    assert finished.json()["finishedAt"] is not None

    edited = await client.patch(f"/api/training/workouts/{workout['id']}", json={"note": "schwer"})
    assert edited.json()["note"] == "schwer"

    listed = (await client.get("/api/training/workouts", params={"limit": 5})).json()
    assert listed[0]["id"] == workout["id"]
    assert listed[0]["doneSets"] == 2  # finishing counts the unticked set as well

    second = (await client.post("/api/training/workouts", json={"routineId": routine["id"]})).json()
    last = second["exercises"][0]["last"]
    assert last["summary"] == "10 @ 100 kg, 10"
    assert [(s["weightKg"], s["done"]) for s in second["exercises"][0]["sets"]] == [
        (100.0, False),
        (0.0, False),
    ]

    for item in (second, workout):
        deleted = await client.delete(f"/api/training/workouts/{item['id']}", headers=CSRF)
        assert deleted.status_code == 204


async def test_unknown_workout_is_404(client: AsyncClient) -> None:
    response = await client.get("/api/training/workouts/0198a6f0-0000-7000-8000-000000000001")
    assert response.status_code == 404
