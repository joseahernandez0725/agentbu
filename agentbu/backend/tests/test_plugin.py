"""The plugin seam of the base: registration, middleware order and discovery. No app is needed."""
from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from fastapi import APIRouter, FastAPI
from starlette.middleware.base import BaseHTTPMiddleware

import agentbu.plugin as plugin_module
from agentbu.api.app import create_app
from agentbu.limits import AppLimits
from agentbu.plugin import AppContext, discover_plugins


class _Inner(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        return await call_next(request)


class StubPlugin:
    def __init__(self, name: str = "stub") -> None:
        self.name = name
        self.events: list[str] = []

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        router = APIRouter()

        @router.get("/api/stub")
        async def stub() -> dict[str, str]:
            return {"ok": "yes"}

        app.include_router(router)
        app.add_middleware(_Inner)
        self.events.append("register")

    def lifespan(self, app: FastAPI):
        @asynccontextmanager
        async def run():
            self.events.append("start")
            yield
            self.events.append("stop")

        return run()


def _middleware(app: FastAPI) -> list[str]:
    """Outermost first, as Starlette keeps them."""
    return [m.cls.__name__ for m in app.user_middleware]


def test_the_base_adds_its_middleware_after_the_plugins_in_a_fixed_order():
    app = create_app(None, plugins=[StubPlugin()], limits=AppLimits(cors_allowed_origins=("https://x.example",)))  # type: ignore[arg-type]
    # Outermost to innermost: access log, upload limit, CORS, then whatever the plugin added.
    assert _middleware(app) == ["AccessLog", "UploadLimit", "CORSMiddleware", "_Inner"]


def test_without_cors_origins_the_cors_layer_is_absent():
    app = create_app(None, plugins=[StubPlugin()])  # type: ignore[arg-type]
    assert _middleware(app) == ["AccessLog", "UploadLimit", "_Inner"]


def test_the_title_is_agentbu():
    assert create_app(None).title == "AgentBu"  # type: ignore[arg-type]


def test_with_no_plugin_the_app_has_no_api_routes():
    app = create_app(None)  # type: ignore[arg-type]
    # The base has exactly one route of its own under /api: `POST /api/transactions` (business-data, task 8). An app adds the others.
    assert [p for p in app.openapi()["paths"] if p.startswith("/api")] == ["/api/transactions"]


def test_a_plugin_registers_its_routes_and_runs_its_lifespan():
    plugin = StubPlugin()
    app = create_app(None, plugins=[plugin])  # type: ignore[arg-type]
    assert "/api/stub" in app.openapi()["paths"]
    assert plugin.events == ["register"]

    from starlette.testclient import TestClient

    with TestClient(app) as client:
        assert client.get("/api/stub").json() == {"ok": "yes"}
        assert plugin.events == ["register", "start"]
    assert plugin.events == ["register", "start", "stop"]


class _EntryPoint:
    def __init__(self, name: str, plugin) -> None:
        self.name = name
        self._plugin = plugin

    def load(self):
        return self._plugin


def test_discovery_loads_plugins_by_entry_point_in_name_order(monkeypatch):
    b, a = StubPlugin("b"), StubPlugin("a")
    monkeypatch.setattr(
        "importlib.metadata.entry_points", lambda group: [_EntryPoint("b", b), _EntryPoint("a", a)]
    )
    assert discover_plugins() == [a, b]


def test_two_plugins_with_one_name_stop_the_start(monkeypatch):
    one, two = StubPlugin("same"), StubPlugin("same")
    monkeypatch.setattr(
        "importlib.metadata.entry_points", lambda group: [_EntryPoint("x", one), _EntryPoint("y", two)]
    )
    with pytest.raises(RuntimeError, match="same"):
        discover_plugins()


def test_the_entry_point_group_name_is_stable():
    assert plugin_module.ENTRY_POINT_GROUP == "agentbu.apps"
