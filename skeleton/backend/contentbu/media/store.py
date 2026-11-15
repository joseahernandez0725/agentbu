"""Where the sanitized photo bytes live.

``DbPhotoStore`` keeps them in the ``capture_photos`` table, bound to the caller's session, so a photo and
its capture commit or roll back together. Cloud Run has no persistent disk, which is why photos are in
PostgreSQL. Photos are sanitized to a 2,048 px JPEG at quality 85 (about 0.3 to 1 MB), so the database stays
small for two businesses. A bucket store later is one new class and one setting.
"""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from contentbu.models import CapturePhoto


class PhotoStore(Protocol):
    async def put(self, capture_id: UUID, data: bytes) -> None:
        """Store the bytes in the caller's transaction. Does not commit."""
        ...

    async def get(self, capture_id: UUID) -> bytes:
        """The bytes; ``KeyError`` if missing."""
        ...


class DbPhotoStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def put(self, capture_id: UUID, data: bytes) -> None:
        self._session.add(CapturePhoto(capture_id=capture_id, data=data))
        await self._session.flush()

    async def get(self, capture_id: UUID) -> bytes:
        data = await self._session.scalar(
            select(CapturePhoto.data).where(CapturePhoto.capture_id == capture_id)
        )
        if data is None:
            raise KeyError(str(capture_id))
        return bytes(data)


PHOTO_STORES = ("db",)


def check_photo_store(kind: str) -> None:
    """Fail on an unknown ``PHOTO_STORE`` (``create_app`` calls this at startup)."""
    if kind not in PHOTO_STORES:
        raise ValueError(f"unknown PHOTO_STORE {kind!r}")


def build_photo_store(kind: str, session: AsyncSession) -> PhotoStore:
    """The store named by ``PHOTO_STORE``, bound to ``session``."""
    check_photo_store(kind)
    return DbPhotoStore(session)


__all__ = ["DbPhotoStore", "PHOTO_STORES", "PhotoStore", "build_photo_store", "check_photo_store"]
