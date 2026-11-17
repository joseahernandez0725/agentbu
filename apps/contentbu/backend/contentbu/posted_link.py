"""The public link of a post the owner published (publishing spec, Requirement 5, property P4).

``is_allowed_posted_link`` accepts a string only when it is an ``https`` URL on a domain the pack declares for the
network. The web app has a twin (``apps/contentbu/web/src/publish.ts``) with the same rules.

The character rule comes first on purpose: Python's ``urlsplit`` and a browser read ``https://evil.example\\@x.com`` differently
(Python finds the host ``x.com``, a browser goes to ``evil.example``). Anything the two could read differently contains a character
that this rule removes: a backslash, a space, a control character or a non-ASCII character.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from urllib.parse import urlsplit

MAX_POSTED_LINK_LENGTH = 2048
# A plain host name of well-formed labels: a percent sign, an empty label (".x.com", "x..com") or any other character
# would let a parser decode or read it as a different host.
_HOST_RE = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*")


class InvalidPostedLinkError(ValueError):
    """The posted link is not an https link on one of the network's domains (maps to 422). Never carries the value."""


def _printable_ascii(value: str) -> bool:
    return all(0x21 <= ord(c) <= 0x7E and c != "\\" for c in value)


def is_allowed_posted_link(value: str, domains: Sequence[str]) -> bool:
    """True only for an ``https`` URL, with no credentials and no port but 443, whose host is a declared domain or a subdomain of one."""
    if not domains or not value or len(value) > MAX_POSTED_LINK_LENGTH or not _printable_ascii(value):
        return False
    try:
        parts = urlsplit(value)
        port = parts.port  # raises ValueError for a bad port
    except ValueError:
        return False
    if parts.scheme != "https" or "@" in parts.netloc or port not in (None, 443):
        return False
    host = parts.hostname
    if not host or host.endswith(".") or not _HOST_RE.fullmatch(host):
        return False
    return any(host == d or host.endswith("." + d) for d in domains)


def require_posted_link(value: str, domains: Sequence[str]) -> str:
    """The link, unchanged, or :class:`InvalidPostedLinkError`."""
    if not is_allowed_posted_link(value, domains):
        raise InvalidPostedLinkError("the link must be an https link on one of this network's domains")
    return value


__all__ = ["InvalidPostedLinkError", "MAX_POSTED_LINK_LENGTH", "is_allowed_posted_link", "require_posted_link"]
