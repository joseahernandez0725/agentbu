"""Shared helpers for the capture spec tests (fakes only, real test Postgres)."""

from __future__ import annotations

import re
from contextlib import asynccontextmanager

from sqlalchemy import delete

from contentbu.models import Business, ContentPost
from contentbu.repository import BusinessProfileInput, MemoryRepository

NUMBER_RE = re.compile(r"\d+")


def numbers_in(*texts: str) -> set[str]:
    found: set[str] = set()
    for text in texts:
        found.update(NUMBER_RE.findall(text))
    return found


@asynccontextmanager
async def temp_business(session_factory, name: str = "Capture Co", **profile):
    """A fresh professional-services business; deleted (posts first) on exit."""
    async with session_factory() as session:
        repo = MemoryRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(
                name=name,
                topics=profile.pop("topics", ("tax",)),
                audience=profile.pop("audience", ("smb",)),
                **profile,
            ),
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
