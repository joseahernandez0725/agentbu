"""Helpers for the photo tests: generated images (with EXIF/GPS) and a fictional construction business."""
from __future__ import annotations

from contextlib import asynccontextmanager
from io import BytesIO

from PIL import Image
from sqlalchemy import delete

from contentbu.models import Business, ContentPost
from contentbu.repository import BusinessProfileInput, MemoryRepository

RULE_DATA = {"license_number": "0000000", "license_state": "CA"}


def make_image(fmt: str = "JPEG", size: tuple[int, int] = (64, 48), exif: bool = True, color=(200, 80, 40)) -> bytes:
    """A small image; JPEG and WebP carry EXIF with a GPS block when ``exif`` is true."""
    image = Image.new("RGB", size, color)
    out = BytesIO()
    kwargs = {}
    if exif and fmt in ("JPEG", "WEBP", "PNG"):
        tags = Image.Exif()
        tags[0x010F] = "FakeCameraMaker"  # Make
        tags[0x0112] = 6  # Orientation: rotate 90
        gps = tags.get_ifd(0x8825)
        gps[1] = "N"
        gps[2] = (37.0, 46.0, 30.0)
        gps[3] = "W"
        gps[4] = (122.0, 25.0, 10.0)
        tags[0x8825] = gps
        kwargs["exif"] = tags
    image.save(out, format=fmt, **kwargs)
    return out.getvalue()


@asynccontextmanager
async def temp_construction_business(session_factory, name: str = "Photo Test Contractor", pack: str = "construction"):
    """A fictional business of the given industry; deleted (posts first) on exit. Yields (repo, session, id)."""
    from uuid import uuid4

    async with session_factory() as session:
        repo = MemoryRepository(session)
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
