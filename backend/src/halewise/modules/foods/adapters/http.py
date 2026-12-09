# SPDX-License-Identifier: AGPL-3.0-only

"""Shared HTTP client of the food sources (one per process, closed with the runtime)."""

import math
from typing import Any, Final

import httpx

from halewise.core.http import USER_AGENT
from halewise.core.runtime import Scope
from halewise.modules.foods.ports import FoodSourceError

TIMEOUT: Final = httpx.Timeout(10.0, connect=5.0)
COMPONENT_KEY: Final = "foods.http"


def new_client() -> httpx.AsyncClient:
    """Return a client with the Halewise user agent and short timeouts."""
    return httpx.AsyncClient(
        timeout=TIMEOUT,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
    )


def http_client(scope: Scope) -> httpx.AsyncClient:
    """Return the process-wide client of the food sources."""
    return scope.runtime.component(COMPONENT_KEY, new_client)


async def get_json(
    client: httpx.AsyncClient, url: str, params: dict[str, Any] | None = None, *, allow_404: bool = False
) -> Any:
    """GET ``url`` and return the decoded JSON body (``None`` for a 404 if ``allow_404``).

    Raises:
        FoodSourceError: On network errors, other error statuses or a body that is not JSON.
    """
    try:
        response = await client.get(url, params=params)
    except httpx.HTTPError as exc:
        raise FoodSourceError(f"{url}: {type(exc).__name__}") from exc
    if allow_404 and response.status_code == httpx.codes.NOT_FOUND:
        return None
    if response.status_code >= 400:
        raise FoodSourceError(f"{url}: HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise FoodSourceError(f"{url}: no JSON") from exc


def to_float(value: Any) -> float | None:
    """Return ``value`` as a finite float (numbers or numeric strings with a decimal comma), else ``None``."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip().replace(",", "."))
        except ValueError:
            return None
    else:
        return None
    return number if math.isfinite(number) else None
