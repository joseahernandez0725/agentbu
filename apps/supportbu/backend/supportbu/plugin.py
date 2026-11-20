"""supportbu's plugin: what the app registers on the base's one server.

``plugin`` is the target of the ``agentbu.apps`` entry point in this package's ``pyproject.toml``. ``register`` adds the app's
routers (and, when the app needs them, exception handlers and inner middleware). ``lifespan`` runs the app's startup and
shutdown work. ``migrations_dir`` is where the app's own Alembic branch lives.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from agentbu.plugin import AppContext
from supportbu.api.health import router as health_router


class SupportbuPlugin:
    name = "supportbu"
    migrations_dir = Path(__file__).parent / "migrations" / "versions"

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        app.include_router(health_router)

    def lifespan(self, app: FastAPI) -> AbstractAsyncContextManager[None]:
        @asynccontextmanager
        async def run() -> AsyncIterator[None]:
            yield

        return run()


plugin = SupportbuPlugin()
