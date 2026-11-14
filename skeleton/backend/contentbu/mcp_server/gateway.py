"""ASGI gateway in front of the MCP app: authenticates before any MCP parsing.

ChatGPT and Claude web custom connectors support OAuth or no authentication, not custom
headers, so the primary method is a secret path: ``/mcp/<token>`` with a token labeled
``mcp``. A client that can send headers may use ``Authorization: Bearer <token>`` on
``/mcp`` instead. If both are present and differ the request is refused.

* Authentication (401) and label scope (403) run first, so a bad request never reaches the
  MCP SDK, a tool, or Nebius.
* The token is stripped from the path (and the query string) before the request is
  forwarded, so nothing downstream can log it. Our own access log redacts it too.
* Any path other than ``/mcp`` or ``/mcp/<one segment>`` is refused with the same 401.
"""

from __future__ import annotations

from fastapi import FastAPI
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from contentbu.auth.deps import authenticate
from contentbu.auth.errors import (
    FORBIDDEN_MESSAGE,
    UNAUTHORIZED_MESSAGE,
    AuthenticationError,
    ForbiddenError,
)
from contentbu.mcp_server.server import McpRequestContext, current_context


def _bearer(headers: Headers) -> str | None:
    value = headers.get("authorization")
    if not value:
        return None
    scheme, _, token = value.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


class McpGateway:
    def __init__(self, app: ASGIApp, *, mcp_asgi: ASGIApp, fastapi_app: FastAPI) -> None:
        self.app = app
        self._mcp_asgi = mcp_asgi
        self._fastapi_app = fastapi_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        if path != "/mcp" and not path.startswith("/mcp/"):
            await self.app(scope, receive, send)
            return

        parts = path.split("/")  # "/mcp/<t>" -> ["", "mcp", "<t>"]
        header_token = _bearer(Headers(scope=scope))
        path_token = parts[2] if len(parts) == 3 and parts[2] else None
        refused = (
            len(parts) > 3  # an extra segment, even an empty one
            or (path_token is not None and header_token is not None and path_token != header_token)
        )
        raw = None if refused else (path_token or header_token)

        try:
            if refused:
                raise AuthenticationError()
            async with self._fastapi_app.state.session_factory() as session:
                auth = await authenticate(session, raw, {"mcp"})
        except AuthenticationError:
            await self._reply(scope, receive, send, 401, UNAUTHORIZED_MESSAGE, {"WWW-Authenticate": "Bearer"})
            return
        except ForbiddenError:
            await self._reply(scope, receive, send, 403, FORBIDDEN_MESSAGE)
            return

        current_context.set(McpRequestContext(self._fastapi_app, auth))
        forwarded = {**scope, "path": "/mcp", "raw_path": b"/mcp", "query_string": b""}
        await self._mcp_asgi(forwarded, receive, send)

    @staticmethod
    async def _reply(scope, receive, send, status: int, detail: str, headers: dict | None = None) -> None:
        await JSONResponse({"detail": detail}, status_code=status, headers=headers)(scope, receive, send)


__all__ = ["McpGateway"]
