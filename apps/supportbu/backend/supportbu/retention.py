"""How long quote requests of a demo business are kept: 24 hours (Requirement 10.5), whatever their status.

A loop over the base's ``HandoffRepository.list`` and ``delete`` (the base: "a retention rule is a loop over this"), limited to this
app's quote requests of one business. It runs before a request is created, before the owner's list and at startup. A service that
scales to zero has no timer, so between the last request and the next start an expired item can stay (Requirement 10.8).
"""
from __future__ import annotations

import datetime as dt
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from agentbu.tools.handoff import HandoffRepository

APP = "supportbu"
KIND = "quote_request"
DEMO_RETENTION = dt.timedelta(hours=24)
PURGE_SCAN_LIMIT = 500  # 20 per hour for 24 hours, with room to spare


async def purge_expired(session: AsyncSession, business_id: UUID, *, now: dt.datetime | None = None) -> int:
    """Delete this app's quote requests of ``business_id`` created more than 24 hours before ``now``. Returns how many."""
    moment = now or dt.datetime.now(dt.UTC)
    cutoff = moment - DEMO_RETENTION
    repo = HandoffRepository(session)
    deleted = 0
    for item in await repo.list(business_id, limit=PURGE_SCAN_LIMIT):
        if item.app == APP and item.kind == KIND and item.created_at < cutoff:
            await repo.delete(business_id, item.id)
            deleted += 1
    return deleted


__all__ = ["APP", "DEMO_RETENTION", "KIND", "purge_expired"]
