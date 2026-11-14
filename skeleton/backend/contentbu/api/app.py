"""FastAPI application factory and error mapping.

Error contract:

* unknown / foreign business, idea, post -> 404 (no existence leak)
* invalid status transition (incl. approving a deterministically non-compliant
  post) -> 409 with ``current_status``
* unknown network, empty edit text -> 422
* any Nebius failure -> 502 "Content generation failed. Please try again."
  (the raw provider message is never exposed)
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from contentbu.api.deps import ComponentFactory, nebius_component_factory
from contentbu.api.routes import router
from contentbu.components.nebius import NebiusError
from contentbu.config import get_settings
from contentbu.mcp_server.gateway import McpSpikeGateway
from contentbu.mcp_server.server import build_server
from contentbu.origin import CaptureTooLargeError, InvalidOriginError, OverrideNotAllowedError
from contentbu.repository import NotFoundError
from contentbu.services import EmptyPostTextError, InvalidTransitionError, UnknownNetworkError
from contentbu.style.loader import UnknownStylePackError

NEBIUS_FAILURE_MESSAGE = "Content generation failed. Please try again."


def _json(status_code: int, **body: object) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body)


@dataclass(frozen=True)
class SpikeMcpConfig:
    """TEMPORARY (MCP spike, removed in task 6): shared path token and target business."""

    token: str
    business_id: UUID


def create_app(
    session_factory: async_sessionmaker[AsyncSession],
    component_factory: ComponentFactory = nebius_component_factory,
    apps_dir: Path | str | None = None,
    spike_mcp: SpikeMcpConfig | None = None,
) -> FastAPI:
    mcp_asgi = None
    mcp_server = None
    if spike_mcp is not None:
        mcp_server = build_server()
        # Stateless + JSON: no session affinity needed. DNS-rebinding protection is off
        # for the spike because a quick-tunnel hostname changes on every run; the secret
        # path authenticates instead. Task 6 configures MCP_ALLOWED_HOSTS properly.
        mcp_asgi = mcp_server.streamable_http_app(
            stateless_http=True,
            json_response=True,
            streamable_http_path="/mcp",
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # The SDK requires its session manager to run for the app's lifetime.
        if mcp_server is None:
            yield
        else:
            async with mcp_server.session_manager.run():
                yield

    app = FastAPI(title="ContentBu", lifespan=lifespan)
    app.state.session_factory = session_factory
    app.state.component_factory = component_factory
    app.state.apps_dir = apps_dir
    app.include_router(router)
    if spike_mcp is not None and mcp_asgi is not None:
        app.add_middleware(
            McpSpikeGateway,
            token=spike_mcp.token,
            business_id=spike_mcp.business_id,
            mcp_asgi=mcp_asgi,
            fastapi_app=app,
        )

    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return _json(404, detail="Not found")

    @app.exception_handler(InvalidTransitionError)
    async def _conflict(_: Request, exc: InvalidTransitionError) -> JSONResponse:
        return _json(409, detail=str(exc), current_status=exc.current_status)

    @app.exception_handler(UnknownNetworkError)
    async def _bad_network(_: Request, exc: UnknownNetworkError) -> JSONResponse:
        return _json(422, detail=str(exc))

    @app.exception_handler(EmptyPostTextError)
    async def _empty(_: Request, exc: EmptyPostTextError) -> JSONResponse:
        return _json(422, detail=str(exc))

    @app.exception_handler(InvalidOriginError)
    async def _bad_origin(_: Request, exc: InvalidOriginError) -> JSONResponse:
        return _json(422, detail=str(exc))

    @app.exception_handler(CaptureTooLargeError)
    async def _too_large(_: Request, exc: CaptureTooLargeError) -> JSONResponse:
        return _json(422, detail=str(exc))

    @app.exception_handler(OverrideNotAllowedError)
    async def _no_override(_: Request, exc: OverrideNotAllowedError) -> JSONResponse:
        return _json(422, detail=str(exc))

    @app.exception_handler(UnknownStylePackError)
    async def _bad_pack(_: Request, exc: UnknownStylePackError) -> JSONResponse:
        return _json(500, detail="The business's style pack is unavailable.")

    @app.exception_handler(NebiusError)
    async def _nebius(_: Request, exc: NebiusError) -> JSONResponse:
        return _json(502, detail=NEBIUS_FAILURE_MESSAGE)

    return app


def create_default_app() -> FastAPI:
    """Production entry point: ``uvicorn contentbu.api.app:create_default_app --factory``."""
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
    spike = (
        SpikeMcpConfig(settings.SPIKE_MCP_TOKEN, settings.SPIKE_BUSINESS_ID)
        if settings.SPIKE_MCP_TOKEN and settings.SPIKE_BUSINESS_ID
        else None
    )
    return create_app(
        async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False), spike_mcp=spike
    )


__all__ = ["NEBIUS_FAILURE_MESSAGE", "SpikeMcpConfig", "create_app", "create_default_app"]
