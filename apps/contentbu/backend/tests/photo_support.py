"""Helpers for the photo tests: a fictional construction business (``make_image`` comes from ``agentbu.testing.images``)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from io import BytesIO

from PIL import Image
from sqlalchemy import delete

from agentbu.testing.images import make_image  # noqa: F401  (re-exported for the photo tests)
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput
from contentbu.repository import ContentRepository

RULE_DATA = {"license_number": "0000000", "license_state": "CA"}


@asynccontextmanager
async def temp_construction_business(session_factory, name: str = "Photo Test Contractor", pack: str = "construction"):
    """A fictional business of the given industry; deleted (posts first) on exit. Yields (repo, session, id)."""
    from uuid import uuid4

    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            pack,
            BusinessProfileInput(
                name=f"{name} {uuid4().hex[:8]}",
                rule_data=RULE_DATA if pack == "construction" else {},
                owner_language="es" if pack == "construction" else "en",
                topics=("repairs",),
                audience=("homeowners",),
            ),
        )
        bid = business.id
        try:
            yield repo, session, bid
        finally:
            await session.rollback()
            # Always clean up, even when the test failed: a photo capture left behind would block the
            # session's final ``downgrade base`` (migration 0006 refuses to drop photos).
            async with session_factory() as cleanup:
                await cleanup.execute(delete(ContentPost).where(ContentPost.business_id == bid))
                await cleanup.execute(delete(Business).where(Business.id == bid))
                await cleanup.commit()
