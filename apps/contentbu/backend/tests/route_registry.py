"""The protected routes of the API and the labels each accepts (the C2 route registry).

Tasks 6 and 10 add the MCP and extension routes here, so property C2 covers every
protected entry point. Paths use ``{bid}``, ``{cid}``, ``{iid}``, ``{pid}`` placeholders.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# A 1x1 PNG, written out so the registry needs no image library.
TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
    "0000000c4944415408d763f8cfc000000301010018dd8db00000000049454e44ae426082"
)


@dataclass(frozen=True)
class RouteSpec:
    name: str
    method: str
    path: str
    labels: tuple[str, ...]
    body: dict[str, Any] | None = None
    scoped_to_business: bool = True  # False: the token alone decides the business
    # Multipart routes: form fields and files (``{"photo": (name, bytes, type)}``); ``body`` is then None.
    form: dict[str, str] | None = None
    files: dict[str, tuple[str, bytes, str]] | None = None

    def url(self, ids: dict[str, Any]) -> str:
        return self.path.format(**{k: str(v) for k, v in ids.items()})

    def request_kwargs(self) -> dict[str, Any]:
        """The body arguments for ``httpx``: JSON, or multipart for an upload route."""
        if self.files is not None:
            return {"data": dict(self.form or {}), "files": dict(self.files)}
        return {"json": self.body}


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
    # Construction task 4.1. The body names a capture that does not exist: an accepted token gets a plain 404 from the service,
    # never a write. ``test_the_pwa_token_is_accepted_on_every_protected_route`` knows this route.
    RouteSpec(
        "attach research", "POST", "/api/businesses/{bid}/ideas/{iid}/captures", ("pwa",),
        {"capture_id": "00000000-0000-4000-8000-000000000000"},
    ),
    RouteSpec("reject idea", "POST", "/api/businesses/{bid}/ideas/{iid}/reject", ("pwa",)),
    RouteSpec("update profile", "PUT", "/api/businesses/{bid}/profile", ("pwa",), {"name": "Auth Co"}),
    # Construction task 3.5. A tiny valid PNG; the registry's businesses are professional-services, so an
    # accepted token gets 422 ``photo_not_accepted`` (the K9 regression), never a write or a Nebius call.
    RouteSpec(
        "submit photo", "POST", "/api/businesses/{bid}/captures/photo", ("pwa",),
        form={"note": "a note"}, files={"photo": ("p.png", TINY_PNG, "image/png")},
    ),
]

# Routes where the token alone decides the business (no ``{bid}`` in the path). Hybrid-capture task 7.1.
TOKEN_SCOPED: list[RouteSpec] = [
    RouteSpec(
        "extension capture", "POST", "/api/extension/captures", ("extension",),
        {"content": "tax note", "source_url": "https://www.irs.gov/x"}, scoped_to_business=False,
    ),
    # Publishing task 3.1: which business a pasted ``pwa`` token belongs to.
    RouteSpec("who am i", "GET", "/api/me", ("pwa",), scoped_to_business=False),
    # Business-data task 8 (minimal): the base's own route for the rows a business's owner chose to send. An invented row; the same
    # body twice is `unchanged`, so the registry's repeated calls store nothing new.
    RouteSpec(
        "send transactions", "POST", "/api/transactions", ("extension",),
        {"rows": [{"date": "2026-02-01", "direction": "out", "share_cents": -4500, "description": "THE HOME DEPOT #0623", "row_key": "ab" * 32}]},
        scoped_to_business=False,
    ),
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
    "/api/demo-businesses",  # publishing task 3.2: lists only the ids the deployment declares
]
# Open reads that answer 404 unless the capture is a photo (the registry's capture is text).
OPEN_PHOTO_GETS: list[str] = ["/api/businesses/{bid}/captures/{cid}/photo"]

ALL_LABELS = ("mcp", "extension", "pwa")


@dataclass
class Registry:
    """Mutable holder so later tasks can extend the list in their own test modules."""

    protected: list[RouteSpec] = field(default_factory=lambda: list(PROTECTED))


# The MCP endpoint is not a REST route: the token alone decides the business, only the
# ``mcp`` label is accepted, and the token travels in the path or a bearer header.
MCP_LABELS = ("mcp",)
