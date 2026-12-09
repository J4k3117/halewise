# SPDX-License-Identifier: AGPL-3.0-only

"""Errors and their RFC 9457 problem+json responses.

Raise a :class:`HalewiseError` subclass from services; the handlers installed by
:func:`install_exception_handlers` turn it into ``application/problem+json``. ``NotImplementedError``
becomes ``501 not_implemented`` so skeleton endpoints answer cleanly until their work package lands.

Details shown to the user are a :class:`~halewise.core.i18n.Text` (English and German); the handlers answer in the
user's language (``settings`` module, English by default).
"""

import asyncio
from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Any, ClassVar

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from halewise.contracts.errors import PROBLEM_MEDIA_TYPE, ErrorCode, Problem, ProblemFieldError
from halewise.core.i18n import DEFAULT_LANGUAGE, Language, Text, tr

log = structlog.get_logger(__name__)

_LANGUAGE_TIMEOUT_S = 2.0
"""An error response never waits longer than this for the language (it falls back to English)."""


class HalewiseError(Exception):
    """Base class of errors that map to a problem+json response.

    Args:
        detail: Explanation for this occurrence (shown to the user; never include secrets). A
            :class:`~halewise.core.i18n.Text` is answered in the user's language; a plain string (e.g. the message
            of an upstream service) as it is.
        code: Override of the class's error code.
        retry_after_s: Seconds after which a retry may succeed (sets ``Retry-After``).

    Attributes:
        detail: The detail in English (logs, ``str()``).
        text: The detail in every language (``None`` without detail).
    """

    status: ClassVar[int] = HTTPStatus.INTERNAL_SERVER_ERROR
    code: ClassVar[str] = ErrorCode.INTERNAL_ERROR
    title: ClassVar[str] = "Internal error"

    def __init__(
        self, detail: str | Text | None = None, *, code: str | None = None, retry_after_s: float | None = None
    ) -> None:
        text = Text(detail, detail) if isinstance(detail, str) else detail
        super().__init__(text.en if text is not None and text.en else self.title)
        self.text: Text | None = text
        self.detail: str | None = text.en if text is not None else None
        self.error_code = code or self.code
        self.retry_after_s = retry_after_s

    def detail_in(self, language: Language) -> str | None:
        """Return the detail in ``language`` (``None`` without detail)."""
        return self.text.get(language) if self.text is not None else None


class UnauthorizedError(HalewiseError):
    """Missing or wrong token."""

    status = HTTPStatus.UNAUTHORIZED
    code = ErrorCode.UNAUTHORIZED
    title = "Unauthorized"


class NotFoundError(HalewiseError):
    """The addressed resource does not exist."""

    status = HTTPStatus.NOT_FOUND
    code = ErrorCode.NOT_FOUND
    title = "Not found"


class ConflictError(HalewiseError):
    """The request conflicts with the current state (e.g. a run is already active)."""

    status = HTTPStatus.CONFLICT
    code = ErrorCode.CONFLICT
    title = "Conflict"


class ValidationFailedError(HalewiseError):
    """Input is syntactically valid but violates a domain rule."""

    status = HTTPStatus.UNPROCESSABLE_ENTITY
    code = ErrorCode.VALIDATION_ERROR
    title = "Validation failed"


class RateLimitedError(HalewiseError):
    """An upstream limit was hit; retry later."""

    status = HTTPStatus.TOO_MANY_REQUESTS
    code = ErrorCode.RATE_LIMITED
    title = "Rate limited"


class UnavailableError(HalewiseError):
    """A module, adapter or upstream service is not available."""

    status = HTTPStatus.SERVICE_UNAVAILABLE
    code = ErrorCode.UNAVAILABLE
    title = "Unavailable"


def problem_response(
    status: int,
    code: str,
    title: str,
    detail: str | None = None,
    *,
    instance: str | None = None,
    errors: Sequence[ProblemFieldError] | None = None,
    retry_after_s: float | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build an ``application/problem+json`` response.

    Args:
        status: HTTP status code.
        code: Stable machine-readable code.
        title: Short summary of the problem type.
        detail: Explanation for this occurrence.
        instance: URI of the failing request.
        errors: Validation errors.
        retry_after_s: Seconds until a retry may succeed (also sets ``Retry-After``).
        headers: Extra response headers.

    Returns:
        The response.
    """
    problem = Problem(
        title=title,
        status=status,
        detail=detail,
        instance=instance,
        code=code,
        errors=list(errors) if errors is not None else None,
        retry_after_s=retry_after_s,
    )
    all_headers = dict(headers or {})
    if retry_after_s is not None:
        all_headers["Retry-After"] = str(max(0, round(retry_after_s)))
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=all_headers or None,
    )


_STATUS_CODES: Mapping[int, str] = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    409: ErrorCode.CONFLICT,
    413: ErrorCode.PAYLOAD_TOO_LARGE,
    422: ErrorCode.VALIDATION_ERROR,
    429: ErrorCode.RATE_LIMITED,
    501: ErrorCode.NOT_IMPLEMENTED,
    503: ErrorCode.UNAVAILABLE,
}


def _status_title(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Error"


async def request_language(request: Request) -> Language:
    """Return the user's language for an error response (English if it cannot be read, e.g. without database)."""
    from halewise.core.runtime import Runtime  # runtime imports this module

    runtime = getattr(request.app.state, "runtime", None)
    if not isinstance(runtime, Runtime):
        return DEFAULT_LANGUAGE
    try:
        async with asyncio.timeout(_LANGUAGE_TIMEOUT_S), runtime.scope() as scope:
            return await scope.language()
    except (OSError, TimeoutError, SQLAlchemyError, HalewiseError):
        return DEFAULT_LANGUAGE


async def _handle_halewise_error(request: Request, exc: HalewiseError) -> JSONResponse:
    language = await request_language(request) if exc.text is not None else DEFAULT_LANGUAGE
    return problem_response(
        exc.status,
        exc.error_code,
        exc.title,
        exc.detail_in(language),
        instance=request.url.path,
        retry_after_s=exc.retry_after_s,
    )


async def _handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else None
    return problem_response(
        exc.status_code,
        _STATUS_CODES.get(exc.status_code, ErrorCode.BAD_REQUEST if exc.status_code < 500 else "error"),
        _status_title(exc.status_code),
        detail,
        instance=request.url.path,
        headers=exc.headers,
    )


async def _handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        ProblemFieldError(
            loc=[str(part) for part in error.get("loc", ())], msg=error["msg"], type=error["type"]
        )
        for error in exc.errors()
    ]
    return problem_response(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        ErrorCode.VALIDATION_ERROR,
        "Validation failed",
        tr(
            await request_language(request),
            "The request does not have the expected format.",
            "Die Anfrage passt nicht zum erwarteten Format.",
        ),
        instance=request.url.path,
        errors=errors,
    )


async def _handle_not_implemented(request: Request, exc: NotImplementedError) -> JSONResponse:
    return problem_response(
        HTTPStatus.NOT_IMPLEMENTED,
        ErrorCode.NOT_IMPLEMENTED,
        "Not implemented",
        str(exc) or "This endpoint is part of the contract but not implemented yet.",
        instance=request.url.path,
    )


async def _handle_database_error(request: Request, exc: DBAPIError) -> JSONResponse:
    """An ID that is no UUID cannot exist: answer ``404`` instead of a server error (UX-05)."""
    if "invalid UUID" in str(exc.orig if exc.orig is not None else exc):
        return problem_response(
            HTTPStatus.NOT_FOUND,
            ErrorCode.NOT_FOUND,
            "Not found",
            tr(
                await request_language(request),
                "The requested item does not exist (invalid ID).",
                "Das gesuchte Element gibt es nicht (ungültige ID).",
            ),
            instance=request.url.path,
        )
    return await _handle_unexpected(request, exc)


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_error", path=request.url.path, error_type=type(exc).__name__, exc_info=exc)
    return problem_response(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        ErrorCode.INTERNAL_ERROR,
        "Internal error",
        tr(
            await request_language(request),
            "Something went wrong. The details are in the server log.",
            "Etwas ist schiefgelaufen. Die Einzelheiten stehen im Server-Log.",
        ),
        instance=request.url.path,
    )


def install_exception_handlers(app: FastAPI) -> None:
    """Register problem+json handlers for Halewise errors, HTTP errors, validation errors and ``NotImplementedError``."""
    handlers: dict[type[Exception], Any] = {
        HalewiseError: _handle_halewise_error,
        StarletteHTTPException: _handle_http_exception,
        RequestValidationError: _handle_validation_error,
        NotImplementedError: _handle_not_implemented,
        DBAPIError: _handle_database_error,
        Exception: _handle_unexpected,
    }
    for exc_class, handler in handlers.items():
        app.add_exception_handler(exc_class, handler)
