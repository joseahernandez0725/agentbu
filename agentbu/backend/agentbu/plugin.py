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
from dataclasses import dataclass, fields, make_dataclass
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


def combine_limits(base: AppLimits, offered: Sequence[tuple[str, AppLimits]]) -> AppLimits:
    """One limits object that has the fields of the base and of every app.

    Each app may offer its own ``AppLimits`` subclass. The result is an instance of **every** offered class (one class that
    inherits them all), so each app reads its own fields from ``app.state.limits`` as before and ``isinstance`` holds for each.

    * No app offers limits: the base's.
    * Only the most-derived offered classes are combined: a class that another offered class already subclasses is dropped (an
      app that offers plain ``AppLimits`` beside one that offers a subclass gives that subclass). Listing a class next to its own
      subclass as bases has no consistent method resolution order, so it must never reach ``make_dataclass``.
    * One class left: that class (an app alone on the base runs exactly as before).
    * **Fields of an app's subclass need a default** (or ``field(kw_only=True)``). ``AppLimits`` gives every field a default, so
      ``dataclasses`` already refuses a subclass with a plain required field; with ``kw_only`` a required field works here too,
      because the combined object is always built with keywords.
    * A field that several apps' limits have (every base field, at least) must have the same value in all of them; otherwise the
      start stops, naming the field and the apps, never the values (a value can be a secret). Every app builds its limits from the
      same environment, so the base fields agree unless an app overrides one, which is then a decision to make on purpose.
    """
    if not offered:
        return base
    for name, limits in offered:
        if not isinstance(limits, AppLimits):
            raise TypeError(f"the limits of app {name!r} must be an AppLimits")
    classes: list[type[AppLimits]] = []
    for _, limits in offered:
        if type(limits) not in classes:
            classes.append(type(limits))
    # Keep only the most-derived classes, in the order offered: drop any class another offered class already subclasses.
    classes = [c for c in classes if not any(o is not c and issubclass(o, c) for o in classes)]
    combined_class = classes[0] if len(classes) == 1 else make_dataclass(
        "CombinedLimits", [], bases=tuple(classes), frozen=True
    )
    values: dict[str, object] = {f.name: getattr(base, f.name) for f in fields(base)}
    owners: dict[str, str] = {}
    for name, limits in offered:
        for f in fields(limits):
            value = getattr(limits, f.name)
            if f.name in owners and values[f.name] != value:
                raise RuntimeError(f"apps {owners[f.name]!r} and {name!r} set different values for the limit {f.name!r}")
            values[f.name] = value
            owners.setdefault(f.name, name)
    return combined_class(**values)


def plugin_limits(plugins: Sequence[AgentApp], settings: Settings) -> AppLimits:
    """The limits for a default start: the base's, combined with the limits every installed app offers (``build_limits``)."""
    offered = [(p.name, p.build_limits()) for p in plugins if getattr(p, "build_limits", None) is not None]
    return combine_limits(AppLimits.from_settings(settings), offered)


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
