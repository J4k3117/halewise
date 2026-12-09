# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP security for a single-user app without login.

* **CSRF guard**: mutating requests (POST/PUT/PATCH/DELETE) must send ``Content-Type: application/json`` or
  the header ``X-Halewise: 1``. Browsers cannot send either cross-site without a CORS preflight, and Halewise
  allows no CORS. Multipart uploads therefore always need ``X-Halewise: 1``.
* **TrustedHost**: only configured host names are accepted (protects against DNS rebinding).
* **Security headers**: Content-Security-Policy, ``nosniff``, no framing, same-origin referrers.
* **Access token** (optional, ``HALEWISE_ACCESS_TOKEN``): every request needs ``Authorization: Bearer <token>``
  or the cookie set by visiting any page once with ``?access_token=<token>`` (kept for 400 days). A browser page
  without it gets a small form to enter the token (a home-screen app on a phone has no address bar).

All middlewares are pure ASGI so streaming responses (SSE) pass through unbuffered.
"""

import html
import secrets
from collections.abc import Iterable, Sequence
from http import HTTPStatus
from typing import Final
from urllib.parse import parse_qsl, urlencode

from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import HTMLResponse, RedirectResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from halewise.contracts.errors import ErrorCode
from halewise.core.config import Settings
from halewise.core.errors import problem_response

MUTATING_METHODS: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})
"""Methods that change state and are subject to the CSRF guard."""

CSRF_HEADER: Final = "X-Halewise"
"""Header that marks a request as sent by the Halewise frontend; value must be ``1``."""

ACCESS_COOKIE: Final = "halewise_access_token"
"""Cookie holding the optional access token."""

ACCESS_QUERY_PARAM: Final = "access_token"
"""Query parameter that sets :data:`ACCESS_COOKIE` (then redirects without it)."""

ACCESS_COOKIE_MAX_AGE: Final = 400 * 24 * 3600
"""Lifetime of :data:`ACCESS_COOKIE` in seconds (400 days, the longest browsers keep a cookie): a phone keeps
its access instead of losing it with the browser session."""

TOKEN_FORM: Final = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Halewise – Access</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#282c34;color:#9cdef2;
font:16px system-ui,sans-serif}}form{{display:grid;gap:12px;width:min(90vw,360px)}}input,button{{font:inherit;
padding:10px 12px;border-radius:12px;border:1px solid #355a66;background:#111;color:inherit}}
button{{background:#5a95ed;color:#111;border:0}}</style></head>
<body><form method="get" action="{action}"><h1>Halewise</h1>
<label for="t">Access token (in the link after <code>access_token=</code>)</label>
<input id="t" name="access_token" type="password" autocomplete="current-password" required autofocus>
<button type="submit">Open</button></form></body></html>
"""
"""Page for a browser navigation without the token; submitting it sets the cookie like the ``?access_token=`` link."""

PUBLIC_PATHS: Final = (
    "/api/system/health",
    "/manifest.webmanifest",
    "/favicon.svg",
    "/api/integrations/withings/callback",
)
"""Paths reachable without the access token: the health check, the web app manifest (a phone fetches it
without cookies when Halewise is added to the home screen) and the Withings login callback (the browser comes
back from withings.com without the ``SameSite=Strict`` cookie; the one-time OAuth ``state`` protects it)."""

PUBLIC_PREFIXES: Final = ("/icons",)
"""Path prefixes reachable without the access token: the app icons of the manifest (static, nothing personal)."""


def is_json_content_type(value: str | None) -> bool:
    """Return whether a ``Content-Type`` header denotes JSON (``application/json`` or ``application/*+json``)."""
    if not value:
        return False
    media_type = value.split(";", 1)[0].strip().lower()
    return media_type == "application/json" or (
        media_type.startswith("application/") and media_type.endswith("+json")
    )


def _matches_prefix(path: str, prefixes: Iterable[str]) -> bool:
    return any(path == prefix or path.startswith(prefix.rstrip("/") + "/") for prefix in prefixes)


class CsrfGuardMiddleware:
    """Reject mutating requests that are neither JSON nor marked with ``X-Halewise: 1``.

    Args:
        app: Wrapped ASGI app.
        exempt_prefixes: Path prefixes with their own authentication (none by default).
    """

    def __init__(self, app: ASGIApp, *, exempt_prefixes: Sequence[str] = ()) -> None:
        self.app = app
        self.exempt_prefixes = tuple(exempt_prefixes)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Process one ASGI connection."""
        if (
            scope["type"] == "http"
            and scope["method"] in MUTATING_METHODS
            and not _matches_prefix(scope["path"], self.exempt_prefixes)
        ):
            headers = Headers(scope=scope)
            if headers.get(CSRF_HEADER) != "1" and not is_json_content_type(headers.get("content-type")):
                response = problem_response(
                    HTTPStatus.FORBIDDEN,
                    ErrorCode.CSRF_CHECK_FAILED,
                    "CSRF check failed",
                    f"Mutating requests need 'Content-Type: application/json' or the header '{CSRF_HEADER}: 1'.",
                    instance=scope["path"],
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Add security headers to every HTTP response (existing headers are kept).

    Args:
        app: Wrapped ASGI app.
        content_security_policy: CSP header value.
        csp_exempt_prefixes: Paths without CSP (the API docs load assets from a CDN).
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        content_security_policy: str,
        csp_exempt_prefixes: Sequence[str] = ("/api/docs",),
    ) -> None:
        self.app = app
        self.csp = content_security_policy
        self.csp_exempt_prefixes = tuple(csp_exempt_prefixes)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Process one ASGI connection."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        with_csp = not _matches_prefix(scope["path"], self.csp_exempt_prefixes)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if with_csp:
                    headers.setdefault("Content-Security-Policy", self.csp)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "same-origin")
                headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
            await send(message)

        await self.app(scope, receive, send_with_headers)


class AccessTokenMiddleware:
    """Require a shared access token (only installed when ``HALEWISE_ACCESS_TOKEN`` is set).

    Args:
        app: Wrapped ASGI app.
        token: The expected token.
        exempt_paths: Exact paths reachable without the token (health check, web app manifest).
        exempt_prefixes: Path prefixes of public static files (``/icons``).
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        token: str,
        exempt_paths: Sequence[str] = PUBLIC_PATHS,
        exempt_prefixes: Sequence[str] = PUBLIC_PREFIXES,
    ) -> None:
        self.app = app
        self.token = token
        self.exempt_paths = frozenset(exempt_paths)
        self.exempt_prefixes = tuple(exempt_prefixes)

    def _valid(self, candidate: str | None) -> bool:
        return candidate is not None and secrets.compare_digest(candidate.encode(), self.token.encode())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Process one ASGI connection."""
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        if path in self.exempt_paths or _matches_prefix(path, self.exempt_prefixes):
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        query = dict(parse_qsl(scope.get("query_string", b"").decode("latin-1")))
        if scope["type"] == "http" and self._valid(query.get(ACCESS_QUERY_PARAM)):
            query.pop(ACCESS_QUERY_PARAM)
            target = path + (f"?{urlencode(query)}" if query else "")
            redirect = RedirectResponse(target, status_code=HTTPStatus.SEE_OTHER)
            redirect.set_cookie(
                ACCESS_COOKIE,
                self.token,
                max_age=ACCESS_COOKIE_MAX_AGE,
                httponly=True,
                samesite="strict",
                path="/",
            )
            await redirect(scope, receive, send)
            return
        authorization = headers.get("authorization", "")
        bearer = authorization[7:] if authorization.lower().startswith("bearer ") else None
        cookie = _cookie_value(headers.get("cookie"), ACCESS_COOKIE)
        if self._valid(bearer) or self._valid(cookie):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if (
            scope["method"] == "GET"
            and "text/html" in headers.get("accept", "")
            and not path.startswith("/api/")
        ):
            form = TOKEN_FORM.format(action=html.escape(path, quote=True))
            await HTMLResponse(form, status_code=HTTPStatus.UNAUTHORIZED)(scope, receive, send)
            return
        response = problem_response(
            HTTPStatus.UNAUTHORIZED,
            ErrorCode.UNAUTHORIZED,
            "Access token required",
            "Open Halewise once with ?access_token=<token> or send 'Authorization: Bearer <token>'.",
            instance=path,
        )
        await response(scope, receive, send)


def _cookie_value(header: str | None, name: str) -> str | None:
    if not header:
        return None
    for item in header.split(";"):
        key, _, value = item.strip().partition("=")
        if key == name:
            return value
    return None


def install_security(app: FastAPI, settings: Settings) -> None:
    """Install TrustedHost, security headers, optional access token and the CSRF guard (outermost first)."""
    app.add_middleware(CsrfGuardMiddleware)
    if settings.access_token is not None and settings.access_token.get_secret_value():
        app.add_middleware(AccessTokenMiddleware, token=settings.access_token.get_secret_value())
    app.add_middleware(
        SecurityHeadersMiddleware,
        content_security_policy=settings.content_security_policy,
        csp_exempt_prefixes=("/api/docs",),
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
