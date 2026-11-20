"""ContentBu's plugin: what the app registers on the base's one server.

``plugin`` is the target of the ``agentbu.apps`` entry point in this package's ``pyproject.toml``. ``register``
adds the routers, the handlers for ContentBu's own errors and the MCP gateway (the innermost middleware). ``lifespan``
runs the MCP session manager, which the SDK requires for the application's lifetime.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings

import contentbu.models  # noqa: F401  (loading the app registers its tables on the base's metadata)
from agentbu.api.app import json_error
from agentbu.api.uploads import TOO_LARGE_BODY
from agentbu.plugin import AppContext
from contentbu.api.deps import ComponentFactory, nebius_component_factory
from contentbu.api.health import router as health_router
from contentbu.api.routes import PhotoTooLargeError, devices_router, extension_router, router
from contentbu.config import get_contentbu_settings
from contentbu.limits import ContentBuLimits
from contentbu.mcp_server.gateway import McpGateway
from contentbu.mcp_server.server import build_server
from contentbu.posted_link import InvalidPostedLinkError
from contentbu.services import (
    EmptyPostTextError,
    InvalidTransitionError,
    UnknownLanguageError,
    UnknownNetworkError,
)
from contentbu.services.photo_capture import NoteTooLongError, PhotoNeedsNoteError, PhotoNotAcceptedError
from contentbu.services.research import ResearchNotEligibleError

LOCALHOST_HOSTS = ["127.0.0.1:*", "localhost:*", "[::1]:*"]


def mcp_transport_security(hosts: tuple[str, ...]) -> TransportSecuritySettings:
    """Host check of the MCP SDK from ``MCP_ALLOWED_HOSTS``.

    Empty: localhost only. ``*``: no host check (a throwaway quick tunnel, whose name changes
    on every run; the secret path still authenticates). Otherwise exactly the listed public
    names, with and without a port. Browsers' ``Origin`` headers are never allowed: the
    connectors call from a server.
    """
    if "*" in hosts:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)
    allowed = list(LOCALHOST_HOSTS) if not hosts else [h for name in hosts for h in (name, f"{name}:*")]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=allowed, allowed_origins=[]
    )


class ContentBuPlugin:
    name = "contentbu"

    def __init__(
        self,
        component_factory: ComponentFactory = nebius_component_factory,
        contentbu_industries_dir: Path | str | None = None,
    ) -> None:
        self._component_factory = component_factory
        self._contentbu_industries_dir = contentbu_industries_dir

    def build_limits(self) -> ContentBuLimits:
        return ContentBuLimits.from_settings(get_contentbu_settings())

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        limits = ctx.limits
        app.state.component_factory = self._component_factory
        app.state.contentbu_industries_dir = self._contentbu_industries_dir
        # Stateless + JSON: no session affinity needed on Cloud Run, and every request carries
        # its own authentication (the gateway below).
        mcp_server = build_server()
        mcp_asgi = mcp_server.streamable_http_app(
            stateless_http=True,
            json_response=True,
            streamable_http_path="/mcp",
            transport_security=mcp_transport_security(getattr(limits, "mcp_allowed_hosts", ())),
        )
        app.state.contentbu_mcp_server = mcp_server
        app.include_router(health_router)
        app.include_router(router)
        app.include_router(extension_router)
        app.include_router(devices_router)
        # Authenticates /mcp before any MCP parsing (the innermost of the middlewares).
        app.add_middleware(McpGateway, mcp_asgi=mcp_asgi, fastapi_app=app)

        @app.exception_handler(InvalidTransitionError)
        async def _conflict(_: Request, exc: InvalidTransitionError) -> JSONResponse:
            return json_error(409, detail=str(exc), code="conflict", current_status=exc.current_status)

        @app.exception_handler(UnknownNetworkError)
        async def _bad_network(_: Request, exc: UnknownNetworkError) -> JSONResponse:
            return json_error(422, detail=str(exc), code="validation")

        @app.exception_handler(UnknownLanguageError)
        async def _bad_language(_: Request, exc: UnknownLanguageError) -> JSONResponse:
            return json_error(422, detail=str(exc), code="validation")

        @app.exception_handler(EmptyPostTextError)
        async def _empty(_: Request, exc: EmptyPostTextError) -> JSONResponse:
            return json_error(422, detail=str(exc), code="validation")

        @app.exception_handler(InvalidPostedLinkError)
        async def _bad_posted_link(_: Request, exc: InvalidPostedLinkError) -> JSONResponse:
            return json_error(422, detail=str(exc), code="validation")

        @app.exception_handler(PhotoTooLargeError)
        async def _photo_too_large(_: Request, exc: PhotoTooLargeError) -> JSONResponse:
            return json_error(413, **TOO_LARGE_BODY)

        @app.exception_handler(PhotoNotAcceptedError)
        async def _photo_not_accepted(_: Request, exc: PhotoNotAcceptedError) -> JSONResponse:
            return json_error(422, detail=str(exc), code="photo_not_accepted")

        @app.exception_handler(NoteTooLongError)
        async def _note_too_long(_: Request, exc: NoteTooLongError) -> JSONResponse:
            return json_error(422, detail=str(exc), code="note_too_long", max_chars=exc.max_chars)

        @app.exception_handler(PhotoNeedsNoteError)
        async def _photo_needs_note(_: Request, exc: PhotoNeedsNoteError) -> JSONResponse:
            return json_error(422, detail=str(exc), code="photo_needs_note")

        @app.exception_handler(ResearchNotEligibleError)
        async def _research_not_eligible(_: Request, exc: ResearchNotEligibleError) -> JSONResponse:
            return json_error(422, detail=str(exc), code="research_not_eligible", reason=exc.reason)

    def lifespan(self, app: FastAPI) -> AbstractAsyncContextManager[None]:
        mcp_server = app.state.contentbu_mcp_server

        @asynccontextmanager
        async def run() -> AsyncIterator[None]:
            # The SDK requires its session manager to run for the app's lifetime.
            async with mcp_server.session_manager.run():
                yield

        return run()


plugin = ContentBuPlugin()
