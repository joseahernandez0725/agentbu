"""Log redaction and the access log (capture spec, Requirement 7.15 and 4.6).

A token in a URL path (``/mcp/<token>``) is the weakest part of the design, so nothing
that logs a request may print it:

* :func:`redact` replaces token-shaped strings (``cbt_<32 hex>_<64 hex>``) and the whole
  segment after ``/mcp/`` with a placeholder.
* :func:`install_log_redaction` installs a log-record factory that redacts every record's
  message, arguments and exception text at creation, so it holds for any library and any
  handler (including pytest's ``caplog``). It also attaches :class:`RedactionFilter` to the
  loggers named in the spec, as defense in depth.
* :class:`AccessLog` is the only access log of the app: method, redacted path, status and
  duration. No query string, no body, no headers. It must be the outermost middleware.
  uvicorn's own access log prints the path before this middleware could redact it, so run
  uvicorn with ``--no-access-log`` (``configure_logging`` also silences it).

Capture content, URLs and titles are never written to a log by this app.
"""

from __future__ import annotations

import logging
import re
import time
import traceback
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

PLACEHOLDER = "[redacted-token]"
TOKEN_PATTERN = re.compile(r"cbt_[0-9a-f]{32}_[0-9a-f]{64}")
# Anything after "/mcp/" is a secret path segment, well-formed or not.
MCP_SEGMENT_PATTERN = re.compile(r"(/mcp/)[^\s/?#'\"]+")

ACCESS_LOGGER = "agentbu.access"
GUARDED_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access", "mcp", "httpx", "fastapi")


def redact(text: str) -> str:
    text = MCP_SEGMENT_PATTERN.sub(r"\1" + PLACEHOLDER, text)
    return TOKEN_PATTERN.sub(PLACEHOLDER, text)


def redact_record(record: logging.LogRecord) -> logging.LogRecord:
    """Redact message, exception text and stack text of ``record`` in place.

    The message is formatted first (``msg % args``) and then redacted, because the
    redaction of a template such as ``"GET /mcp/%s"`` would otherwise eat its own
    placeholder. After this the record carries a finished message and no arguments.
    """
    try:
        message = record.getMessage()
    except Exception:  # a broken format string must not break logging
        message = f"{record.msg!s} {record.args!s}"
    record.msg = redact(message)
    record.args = None
    if record.exc_info and record.exc_info[0] is not None and not record.exc_text:
        record.exc_text = redact("".join(traceback.format_exception(*record.exc_info)).rstrip())
    elif record.exc_text:
        record.exc_text = redact(record.exc_text)
    if record.stack_info:
        record.stack_info = redact(record.stack_info)
    return record


class RedactionFilter(logging.Filter):
    """Redacts a record before a handler formats it. Always lets the record through."""

    def filter(self, record: logging.LogRecord) -> bool:
        redact_record(record)
        return True


_installed = False


def install_log_redaction() -> None:
    """Idempotent. Safe to call from ``create_app`` and from the entry point."""
    global _installed
    if not _installed:
        previous = logging.getLogRecordFactory()

        def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
            return redact_record(previous(*args, **kwargs))

        logging.setLogRecordFactory(factory)
        _installed = True
    redaction = RedactionFilter()
    for name in ("", *GUARDED_LOGGERS):
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactionFilter) for f in logger.filters):
            logger.addFilter(redaction)
        for handler in logger.handlers:
            if not any(isinstance(f, RedactionFilter) for f in handler.filters):
                handler.addFilter(redaction)


def configure_logging(level: int = logging.INFO) -> None:
    """Production logging: redaction on, our access log on, uvicorn's access log off."""
    install_log_redaction()
    logging.getLogger("uvicorn.access").disabled = True
    # The access log and the one-time proxy event of the public routes (agentbu.tools.public) must reach the output at INFO.
    for name in (ACCESS_LOGGER, "agentbu.public"):
        target = logging.getLogger(name)
        target.setLevel(level)
        if not target.handlers and not logging.getLogger().handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
            handler.addFilter(RedactionFilter())
            target.addHandler(handler)
            target.propagate = False


class AccessLog:
    """Pure ASGI middleware: ``METHOD /redacted/path STATUS 12.3ms``. Add it last (outermost)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._logger = logging.getLogger(ACCESS_LOGGER)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            self._logger.info(
                "%s %s %d %.1fms",
                scope.get("method", "-"),
                redact(scope.get("path", "")),
                status,
                (time.perf_counter() - started) * 1000,
            )


__all__ = [
    "ACCESS_LOGGER",
    "AccessLog",
    "PLACEHOLDER",
    "RedactionFilter",
    "configure_logging",
    "install_log_redaction",
    "redact",
    "redact_record",
]
