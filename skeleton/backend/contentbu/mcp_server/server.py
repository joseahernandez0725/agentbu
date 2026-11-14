"""MCP server for the capture spec: the ``save_for_content`` tool.

SPIKE (capture spec, task 1). Everything marked TEMPORARY is replaced in task 6:

* The business comes from ``SPIKE_BUSINESS_ID`` instead of a per-business token.
* ``sources`` and ``origin_app`` are accepted but not stored yet (the origin columns
  arrive with migration 0003). The tool result reports how many links it received,
  only so the manual check can see whether Claude sends them.

SDK: ``mcp==2.3.0`` (the 2.x ``MCPServer``, successor of 1.x ``FastMCP``). Verified
against the installed package: ``MCPServer.tool``, ``streamable_http_app(stateless_http,
json_response, streamable_http_path, transport_security)``, ``session_manager.run()``
(must be started by the host app's lifespan), and ``ToolError`` for tool errors.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID

from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from contentbu.components.nebius import NebiusError
from contentbu.repository import MemoryRepository, NotFoundError
from contentbu.services import CaptureDeps, submit_capture
from contentbu.style.loader import load_style_pack

SAVE_DESCRIPTION = (
    "Save research to the owner's ContentBu so it can become content ideas. "
    "Call this ONLY when the owner explicitly asks to save something for content "
    "(for example 'save this for content'). Put the research the owner wants to keep "
    "in `content`, and include every link you actually used in `sources`."
)

MAX_CONTENT_CHARS = 20_000  # spike guard; configurable in task 6


class SourceItem(BaseModel):
    url: str
    title: str = ""


@dataclass(frozen=True)
class SpikeContext:
    """TEMPORARY: who the current MCP request acts for (set by the gateway)."""

    app: FastAPI
    business_id: UUID


current_context: ContextVar[SpikeContext] = ContextVar("mcp_current_context")


def build_server() -> MCPServer:
    mcp = MCPServer("ContentBu")

    @mcp.tool(name="save_for_content", description=SAVE_DESCRIPTION)
    async def save_for_content(
        content: str = Field(description="The research to keep, in plain text."),
        sources: list[SourceItem] | None = Field(
            default=None, description="Links used for this research (url and optional title)."
        ),
        origin_app: str | None = Field(
            default=None, description="The app the research came from, e.g. ChatGPT or Claude."
        ),
    ) -> str:
        if not content.strip():
            raise ToolError("There is nothing to save: the content is empty.")
        if len(content) > MAX_CONTENT_CHARS:
            raise ToolError(f"That is too long to save (the limit is {MAX_CONTENT_CHARS} characters).")

        ctx = current_context.get()
        app = ctx.app
        try:
            async with app.state.session_factory() as session:
                repo = MemoryRepository(session)
                await repo.get_business(ctx.business_id)
                slug = await repo.get_style_pack_slug(ctx.business_id)
                style_pack = load_style_pack(slug, app.state.apps_dir)
                components = await app.state.component_factory(repo, ctx.business_id, style_pack)
                result = await submit_capture(
                    CaptureDeps(repo, components.classifier, components.idea_generator),
                    ctx.business_id,
                    content,
                )
        except NotFoundError:
            raise ToolError("This connector is not linked to a business.") from None
        except NebiusError:
            raise ToolError("The save did not complete. Try again.") from None

        if result.idea is None:
            # Never repeat the content of a discarded capture.
            return "That looked personal, so it was not saved."
        # SPIKE ONLY: report received links so the manual check can see what Claude sends.
        received = len(sources or [])
        return (
            f"Saved. It became an idea: {result.idea.title}. "
            f"(spike: {received} source link(s) received, origin_app={origin_app or 'none'})"
        )

    return mcp


__all__ = ["SAVE_DESCRIPTION", "SourceItem", "SpikeContext", "build_server", "current_context"]
