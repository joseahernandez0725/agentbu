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

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from contentbu.api.deps import ComponentFactory, nebius_component_factory
from contentbu.api.routes import router
from contentbu.components.nebius import NebiusError
from contentbu.config import get_settings
from contentbu.repository import NotFoundError
from contentbu.services import EmptyPostTextError, InvalidTransitionError, UnknownNetworkError
from contentbu.style.loader import UnknownStylePackError

NEBIUS_FAILURE_MESSAGE = "Content generation failed. Please try again."


def _json(status_code: int, **body: object) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body)


def create_app(
    session_factory: async_sessionmaker[AsyncSession],
    component_factory: ComponentFactory = nebius_component_factory,
    apps_dir: Path | str | None = None,
) -> FastAPI:
    app = FastAPI(title="ContentBu")
    app.state.session_factory = session_factory
    app.state.component_factory = component_factory
    app.state.apps_dir = apps_dir
    app.include_router(router)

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

    @app.exception_handler(UnknownStylePackError)
    async def _bad_pack(_: Request, exc: UnknownStylePackError) -> JSONResponse:
        return _json(500, detail="The business's style pack is unavailable.")

    @app.exception_handler(NebiusError)
    async def _nebius(_: Request, exc: NebiusError) -> JSONResponse:
        return _json(502, detail=NEBIUS_FAILURE_MESSAGE)

    return app


def create_default_app() -> FastAPI:
    """Production entry point: ``uvicorn contentbu.api.app:create_default_app --factory``."""
    engine = create_async_engine(get_settings().DATABASE_URL, pool_pre_ping=True)
    return create_app(async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False))


__all__ = ["NEBIUS_FAILURE_MESSAGE", "create_app", "create_default_app"]
