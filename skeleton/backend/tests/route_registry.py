"""The protected routes of the API and the labels each accepts (the C2 route registry).

Tasks 6 and 10 add the MCP and extension routes here, so property C2 covers every
protected entry point. Paths use ``{bid}``, ``{cid}``, ``{iid}``, ``{pid}`` placeholders.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RouteSpec:
    name: str
    method: str
    path: str
    labels: tuple[str, ...]
    body: dict[str, Any] | None = None
    scoped_to_business: bool = True  # False: the token alone decides the business

    def url(self, ids: dict[str, Any]) -> str:
        return self.path.format(**{k: str(v) for k, v in ids.items()})


PROTECTED: list[RouteSpec] = [
    RouteSpec("submit capture", "POST", "/api/businesses/{bid}/captures", ("pwa",), {"content": "tax note"}),
    RouteSpec(
        "add source", "POST", "/api/businesses/{bid}/captures/{cid}/sources", ("pwa",),
        {"sources": [{"url": "https://www.irs.gov/x", "title": "IRS"}]},
    ),
    RouteSpec("generate", "POST", "/api/businesses/{bid}/ideas/{iid}/generate", ("pwa",), {"network": "linkedin"}),
    RouteSpec("edit post", "PUT", "/api/businesses/{bid}/posts/{pid}", ("pwa",), {"post_text": "A new text."}),
    RouteSpec("approve post", "POST", "/api/businesses/{bid}/posts/{pid}/approve", ("pwa",)),
    RouteSpec("mark posted", "POST", "/api/businesses/{bid}/posts/{pid}/post", ("pwa",)),
    RouteSpec("reject idea", "POST", "/api/businesses/{bid}/ideas/{iid}/reject", ("pwa",)),
    RouteSpec("update profile", "PUT", "/api/businesses/{bid}/profile", ("pwa",), {"name": "Auth Co"}),
]

OPEN_GETS: list[str] = [
    "/api/businesses/{bid}",
    "/api/businesses/{bid}/profile",
    "/api/businesses/{bid}/captures",
    "/api/businesses/{bid}/discarded-count",
    "/api/businesses/{bid}/ideas",
    "/api/businesses/{bid}/posts",
    "/api/businesses/{bid}/posts/{pid}",
    "/api/businesses/{bid}/networks",
    "/api/businesses/{bid}/app",
    "/api/businesses/{bid}/nebius-logs",
]

ALL_LABELS = ("mcp", "extension", "pwa")


@dataclass
class Registry:
    """Mutable holder so later tasks can extend the list in their own test modules."""

    protected: list[RouteSpec] = field(default_factory=lambda: list(PROTECTED))


# The MCP endpoint is not a REST route: the token alone decides the business, only the
# ``mcp`` label is accepted, and the token travels in the path or a bearer header.
MCP_LABELS = ("mcp",)
