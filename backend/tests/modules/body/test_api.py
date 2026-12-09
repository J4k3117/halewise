# SPDX-License-Identifier: AGPL-3.0-only

from httpx import AsyncClient

CSRF = {"X-Halewise": "1"}


async def test_add_list_trend_delete_weight(client: AsyncClient) -> None:
    created = await client.post(
        "/api/body/weights", json={"weightKg": 82.4, "measuredAt": "2026-03-01T07:00:00+01:00"}
    )
    assert created.status_code == 201
    body = created.json()
    assert body["day"] == "2026-03-01"
    assert body["source"] == "manual"

    listed = await client.get("/api/body/weights", params={"from": "2026-03-01", "to": "2026-03-01"})
    assert [item["id"] for item in listed.json()] == [body["id"]]

    trend = await client.get("/api/body/trend", params={"from": "2026-03-01", "to": "2026-03-01"})
    assert trend.json()[0]["scaleKg"] == 82.4

    deleted = await client.delete(f"/api/body/weights/{body['id']}", headers=CSRF)
    assert deleted.status_code == 204
    again = await client.delete(f"/api/body/weights/{body['id']}", headers=CSRF)
    assert again.status_code == 404


async def test_implausible_weight_is_rejected(client: AsyncClient) -> None:
    response = await client.post("/api/body/weights", json={"weightKg": 5})
    assert response.status_code == 422


async def test_body_fat_is_optional_and_checked(client: AsyncClient) -> None:
    implausible = await client.post("/api/body/weights", json={"weightKg": 80, "bodyFatPct": 90})
    assert implausible.status_code == 422

    created = await client.post(
        "/api/body/weights",
        json={"weightKg": 81.0, "bodyFatPct": 19.5, "measuredAt": "2091-05-04T07:00:00+02:00"},
    )
    assert created.status_code == 201
    assert created.json()["bodyFatPct"] == 19.5
    trend = await client.get("/api/body/trend", params={"from": "2091-05-04", "to": "2091-05-04"})
    assert trend.json()[0]["bodyFatPct"] == 19.5
    assert trend.json()[0]["bodyFatTrendPct"] is not None
    deleted = await client.delete(f"/api/body/weights/{created.json()['id']}", headers=CSRF)
    assert deleted.status_code == 204


async def test_delete_without_csrf_header_is_rejected(client: AsyncClient) -> None:
    response = await client.delete("/api/body/weights/0198a6f0-0000-7000-8000-000000000001")
    assert response.status_code == 403


async def test_import_csv_skips_duplicates_and_reports_the_rate(client: AsyncClient) -> None:
    manual = await client.post(
        "/api/body/weights", json={"weightKg": 84.2, "measuredAt": "2025-03-02T09:00:00+01:00"}
    )
    assert manual.status_code == 201
    csv = '"dateTime","weight"\n"2025-03-01 07:00","84.6"\n"2025-03-02 07:10","84.2"\n"2025-03-09 07:05","83.9"\n'
    first = await client.post("/api/body/weights/import", json={"csv": csv})
    assert first.status_code == 200
    assert first.json() == {
        "format": "openscale",
        "imported": 2,
        "duplicates": 1,  # 2 March: same day and weight as the manual entry
        "invalid": 0,
        "firstDay": "2025-03-01",
        "lastDay": "2025-03-09",
    }
    again = await client.post("/api/body/weights/import", json={"csv": csv})
    assert (again.json()["imported"], again.json()["duplicates"]) == (0, 3)

    listed = await client.get("/api/body/weights", params={"from": "2025-03-01", "to": "2025-03-09"})
    assert [item["source"] for item in listed.json()] == ["import", "manual", "import"]

    rate = await client.get("/api/body/rate")
    assert rate.status_code == 200
    assert rate.json()["days"] == 14

    broken = await client.post("/api/body/weights/import", json={"csv": "a,b\n1,2\n"})
    assert broken.status_code == 422
