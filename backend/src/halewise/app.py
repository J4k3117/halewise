# SPDX-License-Identifier: AGPL-3.0-only

"""ASGI application factory.

The app is assembled only from the ``ModuleSpec``s of enabled modules (``[modules].enabled``); adding a
module never requires editing this file. Run it with ``halewise serve``.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import structlog
from fastapi import FastAPI
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope as AsgiScope

from halewise import __version__
from halewise.core.config import Settings, load_settings
from halewise.core.errors import install_exception_handlers
from halewise.core.http import operation_id
from halewise.core.logging import configure_logging
from halewise.core.openapi import build_openapi
from halewise.core.registry import import_adapter_modules, load_modules
from halewise.core.runtime import Runtime, build_runtime
from halewise.core.security import install_security
from halewise.core.system import router as system_router

log = structlog.get_logger(__name__)

API_PREFIX = "/api"


class HalewiseAPI(FastAPI):
    """FastAPI app whose OpenAPI document includes Halewise's extra schemas (problem+json)."""

    def openapi(self) -> dict[str, Any]:
        """Return the (cached) OpenAPI document."""
        if self.openapi_schema is None:
            self.openapi_schema = build_openapi(
                title=self.title, version=self.version, routes=self.routes, description=self.description
            )
        return self.openapi_schema


class SpaStaticFiles(StaticFiles):
    """Static files of the built frontend with single-page-app fallback to ``index.html``."""

    async def get_response(self, path: str, scope: AsgiScope) -> Response:
        """Serve a file; unknown non-API paths get ``index.html`` so client-side routes work."""
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or path == "api" or path.startswith("api/"):
                raise
            return await super().get_response("index.html", scope)


def _find_dist(configured: Path | None, candidate: str) -> Path | None:
    if configured is not None:
        return configured if (configured / "index.html").is_file() else None
    source_root = Path(__file__).resolve().parents[3]
    for base in (Path.cwd(), Path.cwd().parent, source_root):
        path = base / candidate
        if (path / "index.html").is_file():
            return path
    return None


def create_app(settings: Settings | None = None, *, runtime: Runtime | None = None) -> FastAPI:
    """Build the Halewise ASGI app.

    Args:
        settings: Settings to use (default: :func:`halewise.core.config.load_settings`).
        runtime: Prebuilt runtime (tests); default: built from the settings and enabled modules.

    Returns:
        The FastAPI application.
    """
    if runtime is not None:
        settings = runtime.settings
    elif settings is None:
        settings = load_settings()
    configure_logging(settings.log_level, settings.log_format)
    if runtime is None:
        modules = load_modules(settings.modules.enabled)
        import_adapter_modules(modules)
        runtime = build_runtime(settings, modules)
    app_runtime = runtime
    app_settings = settings

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            await app_runtime.prepare_schema()
            async with app_runtime.lifespan("app"):
                log.info("halewise_started", profile=app_settings.profile, modules=app_runtime.module_names)
                yield
        finally:
            await app_runtime.aclose()

    app = HalewiseAPI(
        title="Halewise",
        version=__version__,
        description="Training, nutrition and body weight – with an AI personal trainer.",
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=None,
        redoc_url=None,
        generate_unique_id_function=operation_id,
    )
    app.state.runtime = app_runtime
    install_exception_handlers(app)
    install_security(app, app_settings)
    app.include_router(system_router, prefix=API_PREFIX)
    for spec in app_runtime.modules:
        if spec.router is not None:
            app.include_router(spec.router, prefix=spec.prefix)
    dist = _find_dist(app_settings.frontend_dist, "frontend/dist")
    if dist is not None:
        app.mount("/", SpaStaticFiles(directory=dist, html=True), name="frontend")
    return app
