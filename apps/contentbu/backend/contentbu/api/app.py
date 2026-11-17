"""ContentBu's application: the base's factory with the ContentBu plugin registered.

The error contract of ContentBu's own errors (statuses and ``code`` values) is in :class:`contentbu.plugin.ContentBuPlugin`;
the base's contract (401, 403, 404, 429, 422 validation, 502) is in :mod:`agentbu.api.app`.

* invalid status transition (incl. approving a deterministically non-compliant post) -> 409 with ``current_status``
* unknown network, empty edit text -> 422
* research added to an idea: 404 (idea or capture of another business), 409 (idea no longer new),
  422 ``research_not_eligible`` with a ``reason`` (``photo``, ``search_query``, ``not_business``, ``already_attached``)
* photos: 413 ``photo_too_large``, 422 ``photo_not_accepted``, ``photo_invalid``, ``note_too_long``,
  ``photo_needs_note``
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agentbu.api.app import NEBIUS_FAILURE_MESSAGE
from agentbu.api.app import create_app as create_base_app
from agentbu.api.app import create_default_app as create_default_base_app
from agentbu.limits import AppLimits
from contentbu.limits import ContentBuLimits
from contentbu.api.deps import ComponentFactory, nebius_component_factory
from contentbu.plugin import ContentBuPlugin, mcp_transport_security


def create_app(
    session_factory: async_sessionmaker[AsyncSession],
    component_factory: ComponentFactory = nebius_component_factory,
    contentbu_industries_dir: Path | str | None = None,
    limits: AppLimits | None = None,
    industries_dir: Path | str | None = None,
) -> FastAPI:
    """The application with only ContentBu registered (tests and a ContentBu-only run)."""
    return create_base_app(
        session_factory,
        plugins=[ContentBuPlugin(component_factory, contentbu_industries_dir)],
        industries_dir=industries_dir,
        limits=limits or ContentBuLimits(),
    )


def create_default_app() -> FastAPI:
    """The production application: the base with every installed app (the entry-point group ``agentbu.apps``)."""
    return create_default_base_app()


__all__ = ["NEBIUS_FAILURE_MESSAGE", "create_app", "create_default_app", "mcp_transport_security"]
