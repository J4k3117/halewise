# SPDX-License-Identifier: AGPL-3.0-only

"""Client of the Withings Public API (OAuth2 and measurements), see developer.withings.com.

* Login: the browser goes to :data:`AUTHORIZE_URL` (``scope=user.metrics``) and comes back to the redirect URL
  with ``code`` and ``state``.
* Tokens: ``POST /v2/oauth2`` with ``action=requesttoken`` (``authorization_code`` or ``refresh_token``); access
  tokens live about three hours, refresh tokens a year (a refresh returns a new one).
* Measurements: ``POST /measure`` with ``action=getmeas``, ``meastypes=1,6`` (weight, fat ratio) and
  ``lastupdate``; a value is ``value × 10^unit`` (kg or %). The measures of one group (``grpid``) come from the same
  weighing. Pages with ``more``/``offset``.

Every answer is ``{"status": 0, "body": {...}}``; any other status is an error (401: token invalid).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from urllib.parse import urlencode

import httpx

from halewise.core.http import USER_AGENT
from halewise.core.i18n import Text

AUTHORIZE_URL: Final = "https://account.withings.com/oauth2_user/authorize2"
API_URL: Final = "https://wbsapi.withings.net"
SCOPE: Final = "user.metrics"
WEIGHT: Final = 1
"""Measure type of the body weight (kg)."""
FAT_RATIO: Final = 6
"""Measure type of the body fat ratio (%), estimated by the scale via bioimpedance."""
MEASTYPES: Final = f"{WEIGHT},{FAT_RATIO}"
MAX_PAGES: Final = 50
TIMEOUT: Final = httpx.Timeout(15.0, connect=5.0)


class WithingsError(Exception):
    """Withings refused the request or was unreachable.

    Args:
        text: Message for the user in every language (``str()`` is the English one).
    """

    def __init__(self, text: Text) -> None:
        super().__init__(text.en)
        self.text = text


@dataclass(frozen=True, slots=True)
class Tokens:
    """OAuth tokens of the connected account."""

    access_token: str
    refresh_token: str
    expires_at: datetime
    userid: str


@dataclass(frozen=True, slots=True)
class Weight:
    """One weight of a Withings measure group."""

    grpid: int
    measured_at: datetime
    weight_kg: float
    body_fat_pct: float | None = None
    """Fat ratio of the same weighing, if the scale measured one."""


def new_client() -> httpx.AsyncClient:
    """Return an HTTP client with short timeouts (one per process)."""
    return httpx.AsyncClient(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})


class WithingsClient:
    """Talks to Withings for one configured app (client ID, secret, redirect URL)."""

    def __init__(
        self, http: httpx.AsyncClient, client_id: str, client_secret: str, redirect_uri: str
    ) -> None:
        self._http = http
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri

    def authorize_url(self, state: str) -> str:
        """Return the login page URL for ``state``."""
        query = {
            "response_type": "code",
            "client_id": self._client_id,
            "scope": SCOPE,
            "redirect_uri": self._redirect_uri,
            "state": state,
        }
        return f"{AUTHORIZE_URL}?{urlencode(query)}"

    async def request_token(self, code: str, now: datetime) -> Tokens:
        """Exchange the login ``code`` for tokens."""
        body = await self._post(
            "/v2/oauth2",
            {
                "action": "requesttoken",
                "grant_type": "authorization_code",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "code": code,
                "redirect_uri": self._redirect_uri,
            },
        )
        return _tokens(body, now)

    async def refresh(self, refresh_token: str, now: datetime) -> Tokens:
        """Return new tokens for ``refresh_token``."""
        body = await self._post(
            "/v2/oauth2",
            {
                "action": "requesttoken",
                "grant_type": "refresh_token",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "refresh_token": refresh_token,
            },
        )
        return _tokens(body, now)

    async def weights(self, access_token: str, since: datetime | None) -> list[Weight]:
        """Return the weights changed since ``since`` (all with ``None``), oldest first."""
        weights: list[Weight] = []
        offset: int | None = None
        for _ in range(MAX_PAGES):
            data: dict[str, Any] = {"action": "getmeas", "meastypes": MEASTYPES, "category": "1"}
            if since is not None:
                data["lastupdate"] = str(int(since.timestamp()))
            if offset is not None:
                data["offset"] = str(offset)
            body = await self._post("/measure", data, access_token=access_token)
            for group in body.get("measuregrps") or []:
                weights.extend(_group_weights(group))
            if not body.get("more"):
                break
            offset = int(body.get("offset") or 0)
        return sorted(weights, key=lambda item: item.measured_at)

    async def _post(
        self, path: str, data: dict[str, Any], *, access_token: str | None = None
    ) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
        try:
            response = await self._http.post(API_URL + path, data=data, headers=headers)
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WithingsError(
                Text("Withings cannot be reached right now.", "Withings ist gerade nicht erreichbar.")
            ) from exc
        if not isinstance(payload, dict):
            raise WithingsError(
                Text(
                    "Withings sent an unexpected answer.", "Withings hat eine unerwartete Antwort geschickt."
                )
            )
        status = payload.get("status")
        if status == 401:
            raise WithingsError(
                Text(
                    "The Withings login has expired – please connect again.",
                    "Die Anmeldung bei Withings ist abgelaufen – bitte neu verbinden.",
                )
            )
        if status != 0:
            detail = payload.get("error") or f"Status {status}"
            raise WithingsError(
                Text(
                    f"Withings refused the request ({detail}).",
                    f"Withings hat die Anfrage abgelehnt ({detail}).",
                )
            )
        body = payload.get("body")
        return body if isinstance(body, dict) else {}


def _tokens(body: dict[str, Any], now: datetime) -> Tokens:
    try:
        return Tokens(
            access_token=str(body["access_token"]),
            refresh_token=str(body["refresh_token"]),
            expires_at=now + timedelta(seconds=int(body.get("expires_in") or 10800)),
            userid=str(body.get("userid") or ""),
        )
    except KeyError as exc:
        raise WithingsError(
            Text("Withings sent no access tokens.", "Withings hat keine Zugangsdaten geschickt.")
        ) from exc


def _group_weights(group: dict[str, Any]) -> list[Weight]:
    try:
        grpid = int(group["grpid"])
        measured_at = datetime.fromtimestamp(int(group["date"]), tz=UTC)
    except (KeyError, TypeError, ValueError):
        return []
    measures = [measure for measure in group.get("measures") or [] if isinstance(measure, dict)]
    fat = next(
        (
            pct
            for measure in measures
            if measure.get("type") == FAT_RATIO and (pct := _value(measure)) is not None and 2 < pct < 75
        ),
        None,
    )
    weights: list[Weight] = []
    for measure in measures:
        if measure.get("type") != WEIGHT:
            continue
        kg = _value(measure)
        if kg is not None and 20 < kg < 400:
            weights.append(
                Weight(
                    grpid=grpid,
                    measured_at=measured_at,
                    weight_kg=round(kg, 2),
                    body_fat_pct=None if fat is None else round(fat, 1),
                )
            )
    return weights


def _value(measure: dict[str, Any]) -> float | None:
    try:
        return float(measure["value"]) * 10 ** int(measure["unit"])
    except (KeyError, TypeError, ValueError):
        return None
