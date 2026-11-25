"""supportbu's plugin: what the app registers on the base's one server.

``plugin`` is the target of the ``agentbu.apps`` entry point in this package's ``pyproject.toml``. ``register`` adds the health
route, the public routes (on the base's ``public_router``) and the owner's routes, a body cap for the public conversation route
(the body of a public route is read before its gates run), and the answers for the hand-off errors. ``lifespan`` purges expired
demo requests once at startup. ``migrations_dir`` is the app's own Alembic branch, empty: the app has no table.
"""
from __future__ import annotations

import re
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from agentbu.api.app import json_error
from agentbu.api.uploads import UploadLimit
from agentbu.config import get_settings
from agentbu.plugin import AppContext
from agentbu.tools.handoff import HandoffStoreError, InvalidHandoffTransition
from supportbu.api.health import router as health_router
from supportbu.api.owner import router as owner_router
from supportbu.api.owner_demo import router as owner_demo_router
from supportbu.api.public import CONVERSATION_PATH
from supportbu.api.public import router as public_router
from supportbu.components import ComponentFactory, nebius_components
from supportbu.events import log_event
from supportbu.limits import SupportBuLimits
from supportbu.retention import purge_expired
from supportbu.schemas import MAX_BODY_BYTES


class SupportbuPlugin:
    name = "supportbu"
    migrations_dir = Path(__file__).parent / "migrations" / "versions"

    def __init__(self, components: ComponentFactory = nebius_components) -> None:
        self._components = components
        self._session_factory = None

    def build_limits(self) -> SupportBuLimits:
        return SupportBuLimits.from_settings(get_settings())

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        self._session_factory = ctx.session_factory
        app.state.supportbu_components = self._components
        app.include_router(health_router)
        app.include_router(public_router)
        app.include_router(owner_router)
        app.include_router(owner_demo_router)
        app.add_middleware(UploadLimit, max_bytes=MAX_BODY_BYTES, pattern=re.compile(CONVERSATION_PATH))

        @app.exception_handler(InvalidHandoffTransition)
        async def _conflict(_: Request, exc: InvalidHandoffTransition) -> JSONResponse:
            return json_error(409, detail="That request cannot move to that status.", code="conflict", current_status=exc.current)

        @app.exception_handler(HandoffStoreError)
        async def _store(_: Request, exc: HandoffStoreError) -> JSONResponse:
            return json_error(503, detail="The requests are unavailable right now.", code="store_unavailable")

    def lifespan(self, app: FastAPI) -> AbstractAsyncContextManager[None]:
        @asynccontextmanager
        async def run() -> AsyncIterator[None]:
            await self._purge_at_start(app)
            yield

        return run()

    async def _purge_at_start(self, app: FastAPI) -> None:
        factory = self._session_factory
        if factory is None:
            return
        for business_id in getattr(app.state.limits, "public_business_ids", ()):
            try:
                async with factory() as session:
                    count = await purge_expired(session, business_id, demo_business=True)
                if count:
                    log_event("handoffs_purged", business_id, count=count)
            except Exception:  # a cold start must not fail because of the purge
                log_event("purge_failed", business_id)


plugin = SupportbuPlugin()
