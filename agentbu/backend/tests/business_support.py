"""Helper for the base tests: a fresh business of a made-up industry, deleted on exit."""
from __future__ import annotations

from contextlib import asynccontextmanager

from sqlalchemy import delete

from agentbu.models import Business, ContentPost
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
                await cleanup.execute(delete(ContentPost).where(ContentPost.business_id == bid))
                await cleanup.execute(delete(Business).where(Business.id == bid))
                await cleanup.commit()
