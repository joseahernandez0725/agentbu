"""Pure capture-origin logic: validation, normalization and trust rules.

No I/O and no imports from ``services`` or the repository, so every layer (service,
repository, API, tests) can use the same code.

Rules (capture spec, Requirement 1, 11, 12):

* A source URL must be ``http`` or ``https`` with a host, no credentials, no
  whitespace, at most 2048 characters. Anything else is rejected, never rewritten, so
  accepted values read back unchanged.
* ``captured_at`` is the client's time, clamped to the receive time when it is in the
  future; when absent it is the receive time.
* ``sources[0]`` always equals ``source_url`` / ``source_title`` (first link wins).
* ``verified``: ``manual`` is verified (the owner vouches for it); a search query is
  never verified; ``mcp`` / ``extension`` captures are verified only with a source link.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from typing import Literal
from urllib.parse import urlsplit

SourceType = Literal["manual", "mcp", "extension"]
SOURCE_TYPES: frozenset[str] = frozenset({"manual", "mcp", "extension"})

DEFAULT_MAX_CONTENT_CHARS = 20_000
DEFAULT_MAX_SOURCES = 10
MAX_URL_CHARS = 2048
MAX_TITLE_CHARS = 300
MAX_APP_CHARS = 100

# Origin apps that mean "the owner typed a query". Compared case-insensitively.
SEARCH_ENGINES: frozenset[str] = frozenset({"google"})


class InvalidOriginError(ValueError):
    """An origin field is invalid (maps to 422). The message never echoes the value."""


class CaptureTooLargeError(ValueError):
    """Content or sources exceed the configured caps (maps to 422)."""


class OverrideNotAllowedError(ValueError):
    """Owner override was requested on a capture that is not manual (maps to 422)."""

    def __init__(self) -> None:
        super().__init__("Owner override is only available for manual captures.")


@dataclass(frozen=True, slots=True)
class SourceLink:
    url: str
    title: str = ""


@dataclass(frozen=True, slots=True)
class CaptureOrigin:
    source_type: str = "manual"
    source_url: str = ""
    source_title: str = ""
    origin_app: str = ""
    captured_at: dt.datetime | None = None  # None -> the receive time
    sources: tuple[SourceLink, ...] = ()


def validate_url(url: str) -> str:
    """Return ``url`` unchanged when it is a safe http(s) URL, else raise InvalidOriginError."""
    if not url or len(url) > MAX_URL_CHARS:
        raise InvalidOriginError("A source link is empty or too long.")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise InvalidOriginError("A source link contains spaces or control characters.")
    try:
        parts = urlsplit(url)
        host = parts.hostname
        # Accessing .port validates the port number.
        _ = parts.port
    except ValueError:
        raise InvalidOriginError("A source link is not a valid web address.") from None
    if parts.scheme.lower() not in ("http", "https"):
        raise InvalidOriginError("Source links must start with http:// or https://.")
    if not host:
        raise InvalidOriginError("A source link has no host name.")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise InvalidOriginError("A source link must not contain a user name or password.")
    return url


def _check_text(value: str, limit: int, what: str) -> str:
    if len(value) > limit:
        raise InvalidOriginError(f"The {what} is too long (the limit is {limit} characters).")
    return value


def normalize_origin(
    origin: CaptureOrigin,
    now: dt.datetime,
    *,
    max_sources: int = DEFAULT_MAX_SOURCES,
) -> CaptureOrigin:
    """Validate ``origin`` and return the normalized one to store. Pure."""
    if origin.source_type not in SOURCE_TYPES:
        raise InvalidOriginError("Unknown capture channel.")
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    links = list(origin.sources)
    if len(links) > max_sources:
        raise CaptureTooLargeError(f"Too many source links (the limit is {max_sources}).")
    checked = [
        SourceLink(
            validate_url(link.url),
            _check_text(link.title, MAX_TITLE_CHARS, "source title"),
        )
        for link in links
    ]
    if not checked and origin.source_url:
        checked = [
            SourceLink(
                validate_url(origin.source_url),
                _check_text(origin.source_title, MAX_TITLE_CHARS, "source title"),
            )
        ]
    first = checked[0] if checked else None

    captured_at = origin.captured_at or now
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=dt.UTC)
    if captured_at > now:
        captured_at = now

    return CaptureOrigin(
        source_type=origin.source_type,
        source_url=first.url if first else "",
        source_title=first.title if first else _check_text(origin.source_title, MAX_TITLE_CHARS, "source title"),
        origin_app=_check_text(origin.origin_app, MAX_APP_CHARS, "app name"),
        captured_at=captured_at,
        sources=tuple(checked),
    )


def check_content_size(content: str, max_chars: int = DEFAULT_MAX_CONTENT_CHARS) -> None:
    if len(content) > max_chars:
        raise CaptureTooLargeError(f"That is too long to save (the limit is {max_chars} characters).")


def is_search_query_origin(source_type: str, origin_app: str) -> bool:
    """A capture the owner typed as a query: an extension capture from a search engine."""
    return source_type == "extension" and origin_app.strip().casefold() in SEARCH_ENGINES


def is_own_material(media_type: str, source_type: str, has_sources: bool) -> bool:
    """The owner's own material: a photo (with its note), or a manual capture with no source link.

    Everything else (a chat answer, a page, a note that carries a link) is research: general knowledge the owner
    gathered, which cannot show that the owner did something.
    """
    return media_type == "photo" or (source_type == "manual" and not has_sources)


def is_search_query(origin: CaptureOrigin) -> bool:
    return is_search_query_origin(origin.source_type, origin.origin_app)


def verified_for(source_type: str, origin_app: str, has_sources: bool) -> bool:
    if source_type == "manual":
        return True
    if is_search_query_origin(source_type, origin_app):
        return False
    return has_sources


def compute_verified(origin: CaptureOrigin) -> bool:
    return verified_for(origin.source_type, origin.origin_app, bool(origin.sources))


def with_source_type(origin: CaptureOrigin, source_type: str) -> CaptureOrigin:
    return replace(origin, source_type=source_type)


__all__ = [
    "CaptureOrigin",
    "CaptureTooLargeError",
    "DEFAULT_MAX_CONTENT_CHARS",
    "DEFAULT_MAX_SOURCES",
    "InvalidOriginError",
    "OverrideNotAllowedError",
    "SEARCH_ENGINES",
    "SOURCE_TYPES",
    "SourceLink",
    "check_content_size",
    "compute_verified",
    "is_search_query",
    "is_search_query_origin",
    "normalize_origin",
    "validate_url",
    "verified_for",
]
