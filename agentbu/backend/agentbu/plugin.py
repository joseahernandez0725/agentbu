"""How an app registers on the base.

The base owns one FastAPI application. Each app gives it a plugin: an object with a ``name``, a ``register`` method that
adds the app's routers, error handlers and inner middleware, and a ``lifespan`` method for startup and shutdown work.
The base never imports an app. ``create_default_app`` finds plugins through the Python entry-point group
``agentbu.apps``; tests pass them explicitly.

Middleware order of the application, innermost to outermost: whatever a plugin adds in ``register`` (for example an
authentication gateway), then CORS, the upload limit and the access log, which the base adds after every plugin.
"""
from __future__ import annotations

from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agentbu.limits import AppLimits

if TYPE_CHECKING:
    from agentbu.config import Settings

ENTRY_POINT_GROUP = "agentbu.apps"


@dataclass(frozen=True)
class AppContext:
    """What the base hands a plugin when it registers."""

    session_factory: async_sessionmaker[AsyncSession]
    limits: AppLimits
    industries_dir: Path | str | None = None


@runtime_checkable
class AgentApp(Protocol):
    name: str

    def register(self, app: FastAPI, ctx: AppContext) -> None:
        """Include routers, add exception handlers and inner middleware, store ``app.state`` values."""
        ...

    def lifespan(self, app: FastAPI) -> AbstractAsyncContextManager[None]:
        """Entered by the host for the application's lifetime."""
        ...


def plugin_limits(plugins: Sequence[AgentApp], settings: Settings) -> AppLimits:
    """The limits for a default start: the first plugin that offers its own, else the base's."""
    for plugin in plugins:
        build = getattr(plugin, "build_limits", None)
        if build is not None:
            return build()
    return AppLimits.from_settings(settings)


def discover_plugins() -> list[AgentApp]:
    """The plugins of every installed app (entry-point group ``agentbu.apps``), in name order."""
    from importlib.metadata import entry_points

    found: dict[str, AgentApp] = {}
    for entry in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda e: e.name):
        plugin = entry.load()
        if plugin.name in found:
            raise RuntimeError(f"two plugins named {plugin.name!r} are installed")
        found[plugin.name] = plugin
    return list(found.values())
