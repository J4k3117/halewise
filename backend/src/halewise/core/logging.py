# SPDX-License-Identifier: AGPL-3.0-only

"""Structured logging with structlog (console for development, JSON lines for production).

Secrets stay out of the logs: tracebacks never show local variables (they may hold decrypted API keys,
SEC-09), and the access token of the optional ``?access_token=`` login is masked in uvicorn's access log
(SEC-06).
"""

import importlib.util
import logging
import re
from typing import Final, Literal

import structlog

SECRET_QUERY: Final = re.compile(r"((?:access_token|token|api_key|apikey|key)=)[^&\s\"']+", re.IGNORECASE)
"""Query parameters whose values are masked in access logs."""


class RedactSecrets(logging.Filter):
    """Mask secret query parameters (``?access_token=…``) in log records (uvicorn's access log)."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Rewrite the message arguments in place; never drops a record."""
        if isinstance(record.args, tuple):
            record.args = tuple(
                SECRET_QUERY.sub(r"\1***", value) if isinstance(value, str) else value
                for value in record.args
            )
        if isinstance(record.msg, str):
            record.msg = SECRET_QUERY.sub(r"\1***", record.msg)
        return True


def _install_redaction() -> None:
    for name in ("uvicorn.access", "uvicorn.error"):
        logger = logging.getLogger(name)
        if not any(isinstance(item, RedactSecrets) for item in logger.filters):
            logger.addFilter(RedactSecrets())


def _console_renderer() -> structlog.dev.ConsoleRenderer:
    """Readable console output whose tracebacks never print local variables (they may hold secrets)."""
    if importlib.util.find_spec("rich") is not None:
        formatter: structlog.typing.ExceptionRenderer = structlog.dev.RichTracebackFormatter(
            show_locals=False
        )
    else:
        formatter = structlog.dev.plain_traceback
    return structlog.dev.ConsoleRenderer(exception_formatter=formatter)


def configure_logging(level: str = "info", fmt: Literal["console", "json"] = "console") -> None:
    """Configure structlog and the standard library root logger.

    Args:
        level: Minimum level name (``debug``, ``info``, ``warning``, ``error``).
        fmt: ``console`` for coloured human-readable output, ``json`` for one JSON object per line.
    """
    numeric_level = logging.getLevelNamesMapping()[level.upper()]
    processors: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
    ]
    if fmt == "json":
        processors += [structlog.processors.format_exc_info, structlog.processors.JSONRenderer()]
    else:
        processors.append(_console_renderer())
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        cache_logger_on_first_use=True,
    )
    logging.basicConfig(level=numeric_level, format="%(levelname)s %(name)s: %(message)s")
    _install_redaction()
