"""MCP server of the capture spec: the one tool ``save_for_content``.

SDK: ``mcp==2.3.0`` (the 2.x ``MCPServer``, successor of 1.x ``FastMCP``), verified
against the installed package: ``MCPServer.tool``, ``streamable_http_app(stateless_http,
json_response, streamable_http_path, transport_security)``, ``session_manager.run()`` (the
host app's lifespan starts it) and ``ToolError`` for tool errors.

Who is calling is decided by the gateway (``mcp_server/gateway.py``), which authenticates
the token before any MCP parsing and puts the :class:`AuthContext` in a ``ContextVar``.
The tool takes no business and no override parameter: the token decides the business, and
an MCP capture is never eligible for the owner override.

Flow of one call: validate caps -> take a capture slot of the token's hourly budget ->
``submit_capture`` (classification, privacy boundary, idea) with an ``mcp`` origin. One
call, one capture; the first link is ``source_url``, every link is kept in ``sources``.
A real check showed that a model answering from memory sends no links, so the description
asks it to look up and cite sources first, and the result says plainly when none came.
"""

from __future__ import annotations

import datetime as dt
from contextvars import ContextVar
from dataclasses import dataclass

from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from agentbu.auth.errors import RateLimitExceeded
from agentbu.auth.ratelimit import RateLimiter
from agentbu.auth.tokens import AuthContext
from agentbu.components.nebius import NebiusDailyLimitError, NebiusError
from agentbu.origin import (
    CaptureOrigin,
    CaptureTooLargeError,
    InvalidOriginError,
    SourceLink,
    normalize_origin,
)
from agentbu.repository import NotFoundError
from contentbu.repository import ContentRepository
from contentbu.services import CaptureDeps, submit_capture
from contentbu.services.capture import capture_was_stored
from contentbu.pack import load_style_pack

SAVE_DESCRIPTION = (
    "Save research to the owner's ContentBu so it can become content ideas. "
    "Call this ONLY when the owner explicitly asks to save something for content "
    "(for example 'save this for content'). Before saving, look up and cite your sources: "
    "use your search or browsing tools to find the official pages for any figure, date or "
    "rule, and do not save facts from memory when you can check them. Put the research the "
    "owner wants to keep in `content`, and include every link you actually used in "
    "`sources`. Research saved without any source link cannot be published."
)

NO_SOURCES_RESULT = (
    "Saved, but without sources: its figures can't be published until you add one."
)
PERSONAL_RESULT = "That looked personal, so it was not saved."
NOT_COMPLETED_RESULT = "The save did not complete. Try again."
IDEA_PENDING_RESULT = "Saved, but the idea could not be created yet."


class SourceItem(BaseModel):
    url: str = Field(description="Address of a page you used (http or https).")
    title: str = Field(default="", description="Title of that page, if you know it.")


@dataclass(frozen=True)
class McpRequestContext:
    """Who the current MCP request acts for, set by the gateway after authentication."""

    app: FastAPI
    auth: AuthContext


current_context: ContextVar[McpRequestContext] = ContextVar("mcp_current_context")


def build_server() -> MCPServer:
    mcp = MCPServer("ContentBu")

    @mcp.tool(name="save_for_content", description=SAVE_DESCRIPTION)
    async def save_for_content(
        content: str = Field(description="The research to keep, in plain text."),
        sources: list[SourceItem] | None = Field(
            default=None,
            description="Every link you used for this research (url and optional title).",
        ),
        origin_app: str | None = Field(
            default=None, description="The app the research came from, e.g. ChatGPT or Claude."
        ),
    ) -> str:
        ctx = current_context.get()
        app, auth = ctx.app, ctx.auth
        limits = app.state.limits
        links = tuple(SourceLink(s.url, s.title) for s in (sources or []))

        # 1. Caps, before anything is spent.
        if not content.strip():
            raise ToolError("There is nothing to save: the content is empty.")
        if len(content) > limits.max_content_chars:
            raise ToolError(
                f"That is too long to save (the limit is {limits.max_content_chars} characters)."
            )
        if len(links) > limits.max_sources:
            raise ToolError(f"Too many source links (the limit is {limits.max_sources}).")
        origin = CaptureOrigin(
            source_type="mcp",
            origin_app=(origin_app or "").strip(),
            captured_at=dt.datetime.now(dt.UTC),
            sources=links,
        )
        try:  # unsafe or oversized links are refused here too, before a slot is spent
            normalize_origin(origin, dt.datetime.now(dt.UTC), max_sources=limits.max_sources)
        except (InvalidOriginError, CaptureTooLargeError) as exc:
            raise ToolError(str(exc)) from None

        async with app.state.session_factory() as session:
            repo = ContentRepository(session)
            # 2. The hourly budget of this token, before any Nebius call.
            try:
                await RateLimiter(session, limits).check(auth.token_id, "capture")
            except RateLimitExceeded as exc:
                raise ToolError(exc.message) from None

            # 3. The shared pipeline.
            try:
                slug = await repo.get_style_pack_slug(auth.business_id)
                style_pack = load_style_pack(slug, app.state.contentbu_industries_dir)
                components = await app.state.component_factory(repo, auth.business_id, style_pack)
                result = await submit_capture(
                    CaptureDeps(
                        repo,
                        components.classifier,
                        components.idea_generator,
                        max_content_chars=limits.max_content_chars,
                        max_sources=limits.max_sources,
                    ),
                    auth.business_id,
                    content,
                    origin=origin,
                )
            except (InvalidOriginError, CaptureTooLargeError) as exc:
                raise ToolError(str(exc)) from None
            except NotFoundError:
                raise ToolError("This connector is not linked to a business.") from None
            except NebiusError as exc:
                if capture_was_stored(exc):
                    return IDEA_PENDING_RESULT  # the capture is kept; only the idea is missing
                if isinstance(exc, NebiusDailyLimitError):
                    raise ToolError(str(exc)) from None  # plain words: nothing was saved, and why
                raise ToolError(NOT_COMPLETED_RESULT) from None

        if result.idea is None:
            return PERSONAL_RESULT  # never repeat the content of a discarded capture
        if not links:
            return NO_SOURCES_RESULT
        return f"Saved. It became an idea: {result.idea.title}."

    return mcp


__all__ = [
    "IDEA_PENDING_RESULT",
    "McpRequestContext",
    "NOT_COMPLETED_RESULT",
    "NO_SOURCES_RESULT",
    "PERSONAL_RESULT",
    "SAVE_DESCRIPTION",
    "SourceItem",
    "build_server",
    "current_context",
]
