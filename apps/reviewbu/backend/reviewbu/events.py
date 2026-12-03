"""The app's only log calls. An event is a fixed name, the business id, the mode and counts or rule names; never review text.

A test reads the syntax tree of every other module and fails if it imports ``logging`` or calls ``print``, so this is the one door.
"""
from __future__ import annotations

import logging
import re
from uuid import UUID

_LOG = logging.getLogger("reviewbu")
EVENTS = frozenset(
    {
        "reply_drafted",
        "reply_refused",
        "reply_approved",
        "reply_deleted",
        "replies_purged",
        "purge_failed",
        "limit_reached",
        "store_failed",
    }
)
_RULE = re.compile(r"^[a-z_]+(:[a-z_]+)?$")


def log_event(event: str, business_id: UUID, *, count: int = 0, rules: tuple[str, ...] = ()) -> None:
    """Log ``event`` with ids, a count and rule names only. Anything else is refused before it can reach a log."""
    if event not in EVENTS:
        raise ValueError("unknown event")
    if not isinstance(business_id, UUID) or not isinstance(count, int):
        raise ValueError("bad event fields")
    safe_rules = ",".join(r for r in rules if isinstance(r, str) and _RULE.fullmatch(r))
    _LOG.info("reviewbu %s business=%s count=%d rules=%s", event, business_id, count, safe_rules)


__all__ = ["EVENTS", "log_event"]
