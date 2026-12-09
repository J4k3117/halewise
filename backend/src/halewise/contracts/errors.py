# SPDX-License-Identifier: AGPL-3.0-only

"""Error responses: RFC 9457 problem details (``application/problem+json``)."""

from enum import StrEnum
from typing import Final

from halewise.contracts.base import ContractModel

PROBLEM_MEDIA_TYPE: Final = "application/problem+json"
"""Media type of error responses."""


class ErrorCode(StrEnum):
    """Stable machine-readable error codes used by the core; modules may add their own snake_case codes."""

    BAD_REQUEST = "bad_request"
    UNAUTHORIZED = "unauthorized"
    FORBIDDEN = "forbidden"
    CSRF_CHECK_FAILED = "csrf_check_failed"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    CONFLICT = "conflict"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    VALIDATION_ERROR = "validation_error"
    RATE_LIMITED = "rate_limited"
    INTERNAL_ERROR = "internal_error"
    NOT_IMPLEMENTED = "not_implemented"
    UNAVAILABLE = "unavailable"
    MODULE_DISABLED = "module_disabled"
    ADAPTER_UNAVAILABLE = "adapter_unavailable"
    LLM_UNAVAILABLE = "llm_unavailable"
    PARSE_ERROR = "parse_error"


class ProblemFieldError(ContractModel):
    """One input validation error."""

    loc: list[str | int]
    """Path to the invalid value, e.g. ``["body", "title"]``."""
    msg: str
    type: str


class Problem(ContractModel):
    """RFC 9457 problem details, extended by ``code`` (and ``errors``/``retryAfterS`` where they apply)."""

    type: str = "about:blank"
    """URI identifying the problem type."""
    title: str
    """Short, human-readable summary of the problem type."""
    status: int
    """HTTP status code."""
    detail: str | None = None
    """Explanation specific to this occurrence."""
    instance: str | None = None
    """URI of the request that caused the problem."""
    code: str
    """Stable machine-readable code, see :class:`ErrorCode`."""
    errors: list[ProblemFieldError] | None = None
    """Validation errors (status 422)."""
    retry_after_s: float | None = None
    """Seconds after which a retry may succeed (status 429/503)."""
