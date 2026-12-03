"""reviewbu's plugin: what the app registers on the base's one server.

``plugin`` is the target of the ``agentbu.apps`` entry point in this package's ``pyproject.toml``. ``register`` adds the health route
and the owner's routes, and puts the model-pieces factory on ``app.state``. It adds **no exception handler**: the handler registry is
shared by every app on the server, so the two hand-off errors are answered inside the app's own routes. ``migrations_dir`` is the app's
own Alembic branch, empty: the app has no table.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from agentbu.config import get_settings
from agentbu.plugin import AppContext
from reviewbu.api.health import router as health_router
from reviewbu.api.owner import router as owner_router
from reviewbu.components import ComponentFactory, nebius_components
from reviewbu.limits import ReviewBuLimits


class ReviewbuPlugin:
    name = "reviewbu"
    migrations_dir = Path(__file__).parent / "migrations" / "versions"

    def __init__(self, components: ComponentFactory = nebius_components) -> None:
        self._components = components

    def build_limits(self) -> ReviewBuLimits:
        return ReviewBuLimits.from_settings(get_settings())

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        app.state.reviewbu_components = self._components
        app.include_router(health_router)
        app.include_router(owner_router)

    def lifespan(self, app: FastAPI) -> AbstractAsyncContextManager[None]:
        @asynccontextmanager
        async def run() -> AsyncIterator[None]:
            yield

        return run()


plugin = ReviewbuPlugin()
