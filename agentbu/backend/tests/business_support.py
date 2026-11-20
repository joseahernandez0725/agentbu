"""Helper for the base tests: a fresh business of a made-up industry, deleted on exit.

One ``DELETE`` of the business is enough here: the database cascades the base's rows (profile, captures, counter, logs). An
app's rows that cite a capture (a post's claims) would block that ``DELETE``; the base cannot create them, and an app that does
deletes them first (its suite tests this).
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from sqlalchemy import delete

from agentbu.models import Business
from agentbu.repository import BusinessProfileInput, MemoryRepository


@asynccontextmanager
async def temp_business(session_factory, name: str = "Base Test Co", style_pack: str = "acme", **profile):
    """Yields (repo, session, business id)."""
    async with session_factory() as session:
        repo = MemoryRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            style_pack, BusinessProfileInput(name=name, topics=("tax",), audience=("smb",), **profile)
        )
        bid = business.id
        try:
            yield repo, session, bid
        finally:
            await session.rollback()
            async with session_factory() as cleanup:
                await cleanup.execute(delete(Business).where(Business.id == bid))
                await cleanup.commit()
