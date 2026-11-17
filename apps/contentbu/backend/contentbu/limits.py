"""ContentBu limits: the base ``AppLimits`` plus the capture, MCP and demo-business fields.

``create_app`` stores one of these on ``app.state.limits``; ``create_default_app`` builds it from
:class:`contentbu.config.ContentBuSettings`.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from agentbu.limits import AppLimits, split_csv
from agentbu.origin import DEFAULT_MAX_CONTENT_CHARS, DEFAULT_MAX_SOURCES
from contentbu.config import ContentBuSettings


@dataclass(frozen=True)
class ContentBuLimits(AppLimits):
    max_content_chars: int = DEFAULT_MAX_CONTENT_CHARS
    max_sources: int = DEFAULT_MAX_SOURCES
    # Public host names the MCP endpoint answers to. Empty: localhost only. "*": no host
    # check (for a throwaway quick tunnel; the secret path still authenticates).
    mcp_allowed_hosts: tuple[str, ...] = ()
    # Businesses listed by ``GET /api/demo-businesses`` (publishing spec). Empty: nothing is listed.
    public_demo_business_ids: tuple[UUID, ...] = ()

    @classmethod
    def from_settings(cls, settings: ContentBuSettings) -> ContentBuLimits:  # type: ignore[override]
        return cls(
            **cls._base_fields(settings),
            max_content_chars=settings.CAPTURE_MAX_CONTENT_CHARS,
            max_sources=settings.CAPTURE_MAX_SOURCES,
            mcp_allowed_hosts=split_csv(settings.MCP_ALLOWED_HOSTS),
            public_demo_business_ids=tuple(UUID(v) for v in split_csv(settings.PUBLIC_DEMO_BUSINESS_IDS)),
        )


__all__ = ["ContentBuLimits"]
