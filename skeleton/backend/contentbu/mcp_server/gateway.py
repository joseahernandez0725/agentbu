"""ASGI gateway in front of the MCP app: authenticates ``/mcp/<token>`` first.

SPIKE (capture spec, task 1): the token is a single shared value from
``SPIKE_MCP_TOKEN`` and the business is ``SPIKE_BUSINESS_ID``. Task 6 replaces this
with per-business tokens (label ``mcp``) and the bearer-header alternative.

Order matters: the token is checked BEFORE the MCP SDK parses anything, so a bad
request never reaches a tool and never costs a Nebius call. The path is rewritten to
``/mcp`` before forwarding, so the SDK (and anything it logs) never sees the token.
"""

from __future__ import annotations

import hmac
from uuid import UUID

from fastapi import FastAPI
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from contentbu.mcp_server.server import SpikeContext, current_context

UNAUTHORIZED = {"detail": "Missing or invalid access token."}


class McpSpikeGateway:
    def __init__(
        self,
        app: ASGIApp,
        *,
        token: str,
        business_id: UUID,
        mcp_asgi: ASGIApp,
        fastapi_app: FastAPI,
    ) -> None:
        self.app = app
        self._token = token.encode()
        self._business_id = business_id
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

        parts = path.split("/")  # "/mcp/<token>" -> ["", "mcp", "<token>"]
        supplied = parts[2].encode() if len(parts) == 3 else b""
        if not supplied or not hmac.compare_digest(supplied, self._token):
            response = JSONResponse(
                UNAUTHORIZED, status_code=401, headers={"WWW-Authenticate": "Bearer"}
            )
            await response(scope, receive, send)
            return

        current_context.set(SpikeContext(self._fastapi_app, self._business_id))
        forwarded = {**scope, "path": "/mcp", "raw_path": b"/mcp"}
        await self._mcp_asgi(forwarded, receive, send)


__all__ = ["McpSpikeGateway"]
