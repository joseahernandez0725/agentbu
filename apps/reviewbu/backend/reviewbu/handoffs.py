"""Replies as hand-offs: the app and kind that mark them, what is stored, what the owner sees, and the hourly draft limit.

The limit uses the base's ``PublicLimiter`` under its existing ``business`` scope with a key of its own
(``keyed_hash(key, "reviewbu-draft:" + business_id)``), so it is counted apart from every other limit and needs no change to the
base's table. ``HandoffRepository`` is scoped to a business, not to an app, so every read here keeps only this app's items.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from agentbu.tools.handoff import Handoff
from agentbu.tools.public import BUSINESS_SCOPE, PublicLimiter, keyed_hash
from reviewbu.limits import ReviewBuLimits
from reviewbu.schemas import ReplyOut

APP = "reviewbu"
KIND = "review_reply"
KEY_PREFIX = "reviewbu-draft:"


def is_ours(item: Handoff) -> bool:
    return item.app == APP and item.kind == KIND


def details_of(
    *, review: str, rating: int | None, reviewer_name: str | None, draft: str, language: str, own: bool, demo: bool
) -> dict[str, Any]:
    """Only these seven fields: the cleaned review, the stars, the name, the draft, the language and two flags. No token, no address."""
    return {
        "review": review,
        "rating": rating,
        "reviewer_name": reviewer_name,
        "draft": draft,
        "language": language,
        "own": own,
        "demo": demo,
    }


def to_owner(item: Handoff) -> ReplyOut:
    """What the owner's list shows. A ``done`` item shows no draft: the approved text was never stored (Requirement 9.3)."""
    d = dict(item.details)
    rating = d.get("rating")
    return ReplyOut(
        id=item.id,
        status=item.status,  # type: ignore[arg-type]
        summary=item.summary,
        created_at=item.created_at,
        language="es" if d.get("language") == "es" else "en",
        rating=rating if isinstance(rating, int) else None,
        review=str(d.get("review") or ""),
        own=d.get("own") is True,
        demo=d.get("demo") is True,
        draft=str(d.get("draft") or "") if item.status == "open" else None,
    )


async def take_draft_slot(session: AsyncSession, limits: ReviewBuLimits, business_id: UUID) -> None:
    """Take one draft slot of the business's hour, or raise the base's ``RateLimitExceeded`` (429 with ``Retry-After``)."""
    key = keyed_hash(limits.public_ip_hash_key, KEY_PREFIX + str(business_id))
    await PublicLimiter(session).check(BUSINESS_SCOPE, key, limits.drafts_per_hour)


__all__ = ["APP", "KEY_PREFIX", "KIND", "details_of", "is_ours", "take_draft_slot", "to_owner"]
