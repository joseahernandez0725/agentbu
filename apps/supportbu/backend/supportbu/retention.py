"""How long quote requests are kept, whatever their status: 24 hours for a demo business (Requirement 10.5), 30 days for a real
business (the owner's answer to Question 10).

A loop over the base's ``HandoffRepository.list`` and ``delete`` (the base: "a retention rule is a loop over this"), limited to this
app's quote requests of one business. A request is a demo one when its business is a demo business now or its own ``demo`` flag says
so, so a demo request stays at 24 hours even if its business later stops being public. The purge runs before a request is created,
before the owner's list and, for the demo businesses, at startup. A service that scales to zero has no timer, so between the last
request and the next start an expired item can stay (Requirement 10.8).
"""
from __future__ import annotations

import datetime as dt
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from agentbu.tools.handoff import HandoffRepository

APP = "supportbu"
KIND = "quote_request"
DEMO_RETENTION = dt.timedelta(hours=24)
REAL_RETENTION = dt.timedelta(days=30)
PURGE_SCAN_LIMIT = 500  # the newest 500: 20 per hour for 24 hours, with room to spare; see the handover note for a real business


def retention_for(*, demo_business: bool, item_demo: bool) -> dt.timedelta:
    """24 hours when either the business or the request is a demo one, else 30 days."""
    return DEMO_RETENTION if demo_business or item_demo else REAL_RETENTION


async def purge_expired(
    session: AsyncSession, business_id: UUID, *, demo_business: bool, now: dt.datetime | None = None
) -> int:
    """Delete this app's quote requests of ``business_id`` older than their retention at ``now``. Returns how many."""
    moment = now or dt.datetime.now(dt.UTC)
    repo = HandoffRepository(session)
    deleted = 0
    for item in await repo.list(business_id, limit=PURGE_SCAN_LIMIT):
        if item.app != APP or item.kind != KIND:
            continue
        keep = retention_for(demo_business=demo_business, item_demo=dict(item.details).get("demo") is True)
        if item.created_at < moment - keep:
            await repo.delete(business_id, item.id)
            deleted += 1
    return deleted


__all__ = ["APP", "DEMO_RETENTION", "KIND", "REAL_RETENTION", "purge_expired", "retention_for"]
