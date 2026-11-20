"""Quote requests: created by the server from validated fields, limited per address and per business, and shown to the owner.

The limits use the base's ``PublicLimiter`` under its existing ``ip`` and ``business`` scopes with keys of their own
(``keyed_hash(key, "supportbu-handoff:" + value)``), so they are counted apart from the call limits and need no change to the base's
table. Both are read first and recorded only when both have room, so an attempt over one limit consumes nothing of the other.
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from agentbu.auth.errors import RateLimitExceeded
from agentbu.repository import NotFoundError
from agentbu.tools.handoff import Handoff, HandoffRepository, HandoffStoreError
from agentbu.tools.public import BUSINESS_SCOPE, IP_SCOPE, PublicLimiter, client_ip, keyed_hash
from supportbu.events import log_event
from supportbu.limits import SupportBuLimits
from supportbu.quote_fields import QuoteFields, summary_of
from supportbu.retention import APP, KIND, purge_expired
from supportbu.schemas import OwnerRequestOut

KEY_PREFIX = "supportbu-handoff:"
Sent = Literal["sent", "not_sent"]


def handoff_keys(hash_key: str, address: str, business_id: UUID) -> tuple[str, str]:
    """The keyed hashes that stand for the address and the business in the hand-off limits."""
    return keyed_hash(hash_key, KEY_PREFIX + address), keyed_hash(hash_key, KEY_PREFIX + str(business_id))


async def check_handoff_limits(session: AsyncSession, request: Request, business_id: UUID) -> None:
    """Raise ``RateLimitExceeded`` (the base's 429 with ``Retry-After``) when either limit is used up; else count one attempt."""
    limits = request.app.state.limits
    ip_key, business_key = handoff_keys(limits.public_ip_hash_key, client_ip(request), business_id)
    per_ip = getattr(limits, "handoffs_per_ip_per_hour", SupportBuLimits.handoffs_per_ip_per_hour)
    per_business = getattr(limits, "handoffs_per_business_per_hour", SupportBuLimits.handoffs_per_business_per_hour)
    limiter = PublicLimiter(session)
    for scope, key, limit in ((IP_SCOPE, ip_key, per_ip), (BUSINESS_SCOPE, business_key, per_business)):
        wait = await limiter.retry_after(scope, key, limit)
        if wait:
            raise RateLimitExceeded("public", limit, wait)
    await limiter.check(IP_SCOPE, ip_key, per_ip)
    await limiter.check(BUSINESS_SCOPE, business_key, per_business)


def details_of(found: QuoteFields, *, language: str, demo: bool, incomplete: bool) -> dict[str, object]:
    """Only the validated fields, the language and two flags: no transcript, no address, no user agent, no token."""
    return {**found.as_dict(), "language": language, "demo": demo, "incomplete": incomplete}


async def create_request(
    session: AsyncSession, request: Request, business_id: UUID, found: QuoteFields, *, language: str, incomplete: bool, mode: str
) -> Sent:
    """Purge, check the limits (may raise the 429), then store one quote request. A store failure is ``not_sent``."""
    limits = request.app.state.limits
    demo = business_id in getattr(limits, "public_business_ids", ())
    await purge_expired(session, business_id, demo_business=demo)
    await check_handoff_limits(session, request, business_id)
    try:
        await HandoffRepository(session).create(
            business_id,
            app=APP,
            kind=KIND,
            summary=summary_of(found),
            details=details_of(found, language=language, demo=demo, incomplete=incomplete),
        )
    except HandoffStoreError:
        log_event("handoff_not_stored", business_id, mode=mode)
        return "not_sent"
    log_event("handoff_created", business_id, mode=mode, count=1)
    return "sent"


def is_ours(item: Handoff) -> bool:
    return item.app == APP and item.kind == KIND


async def get_ours(session: AsyncSession, business_id: UUID, handoff_id: UUID) -> Handoff:
    """The request, or the same "not found" as a missing id when it belongs to another app or kind."""
    item = await HandoffRepository(session).get(business_id, handoff_id)
    if not is_ours(item):
        raise NotFoundError("hand-off not found")
    return item


def _text(details: dict[str, object], name: str) -> str | None:
    value = details.get(name)
    return value if isinstance(value, str) else None


def to_owner(item: Handoff) -> OwnerRequestOut:
    d = dict(item.details)
    language = d.get("language")
    return OwnerRequestOut(
        id=item.id,
        status=item.status,  # type: ignore[arg-type]
        summary=item.summary,
        created_at=item.created_at,
        job=_text(d, "job"),
        area=_text(d, "area"),
        when=_text(d, "when"),
        name=_text(d, "name"),
        phone=_text(d, "phone"),
        email=_text(d, "email"),
        language=language if language in ("en", "es") else "en",  # type: ignore[arg-type]
        demo=d.get("demo") is True,
        incomplete=d.get("incomplete") is True,
    )


__all__ = ["check_handoff_limits", "create_request", "details_of", "get_ours", "handoff_keys", "is_ours", "to_owner"]
