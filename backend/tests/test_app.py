# SPDX-License-Identifier: AGPL-3.0-only

from httpx import AsyncClient

from halewise.core.config import ALL_MODULES


async def test_health_reports_database(client: AsyncClient) -> None:
    response = await client.get("/api/system/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] is True


async def test_capabilities_list_all_modules_and_tools(client: AsyncClient) -> None:
    response = await client.get("/api/system/capabilities")
    assert response.status_code == 200
    body = response.json()
    assert set(body["modules"]) == set(ALL_MODULES)
    assert all(tool["name"].split("_", 1)[0] in ALL_MODULES for tool in body["tools"])


async def test_unknown_api_path_is_problem_json(client: AsyncClient) -> None:
    response = await client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
