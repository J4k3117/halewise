# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``integrations`` module (mounted at ``/api``)."""

import html
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import HTMLResponse

from halewise.core.errors import HalewiseError
from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.core.i18n import Language, Text
from halewise.modules.integrations.ports import WithingsConnect, WithingsService, WithingsStatus, WithingsSync

router = APIRouter(
    prefix="/integrations",
    tags=["integrations"],
    generate_unique_id_function=operation_id,
    responses=PROBLEM_RESPONSES,
)

CALLBACK_PATH: Final = "/api/integrations/withings/callback"
"""Where Withings sends the browser back (reachable without the access token, protected by ``state``)."""

BACK_PAGE: Final = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={target}">
<title>Halewise – Withings</title></head>
<body><p>{text} <a href="{target}">{link}</a></p></body></html>
"""

CANCELLED: Final = Text("The Withings login was cancelled.", "Die Anmeldung bei Withings wurde abgebrochen.")
FAILED: Final = Text("The Withings login failed.", "Die Anmeldung bei Withings ist fehlgeschlagen.")
CONNECTED: Final = Text("Withings is connected.", "Withings ist verbunden.")
CONTINUE: Final = Text("Continue to Halewise", "Weiter zu Halewise")


def get_service(scope: ScopeDep) -> WithingsService:
    """Return the Withings service of the request's scope."""
    return scope.service(WithingsService)


ServiceDep = Annotated[WithingsService, Depends(get_service)]


@router.get("/withings")
async def withings_status(service: ServiceDep) -> WithingsStatus:
    """State of the Withings connection."""
    return await service.status()


@router.post("/withings/connect")
async def withings_connect(service: ServiceDep) -> WithingsConnect:
    """Start the login: returns the Withings URL the browser opens."""
    return await service.connect_url()


@router.get("/withings/callback", include_in_schema=False)
async def withings_callback(
    scope: ScopeDep,
    service: ServiceDep,
    code: Annotated[str, Query(max_length=500)] = "",
    state: Annotated[str, Query(max_length=200)] = "",
    error: Annotated[str, Query(max_length=200)] = "",
) -> HTMLResponse:
    """Withings sends the browser back here; a small page then opens the settings (same-site, with the cookie).

    The settings page reads the stable code ``?withings=ok|error`` and shows its own text.
    """
    lang = await scope.language()
    if error or not code:
        return _back("error", CANCELLED.get(lang), status.HTTP_400_BAD_REQUEST, lang)
    try:
        await service.complete(code, state)
    except HalewiseError as exc:
        return _back("error", exc.detail_in(lang) or FAILED.get(lang), exc.status, lang)
    return _back("ok", CONNECTED.get(lang), status.HTTP_200_OK, lang)


def _back(result: str, text: str, code: int, language: Language) -> HTMLResponse:
    target = f"/settings?withings={result}"
    page = BACK_PAGE.format(
        lang=language, target=target, text=html.escape(text), link=html.escape(CONTINUE.get(language))
    )
    return HTMLResponse(page, status_code=code)


@router.post("/withings/sync")
async def withings_sync(service: ServiceDep) -> WithingsSync:
    """Fetch new measurements now."""
    return await service.sync()


@router.delete("/withings", status_code=status.HTTP_204_NO_CONTENT)
async def withings_disconnect(service: ServiceDep) -> None:
    """Disconnect Withings (imported weights stay)."""
    await service.disconnect()
