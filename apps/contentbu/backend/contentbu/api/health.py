"""The app's one health route. It needs no database and no token."""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api/contentbu")


@router.get("/health")
async def health() -> dict[str, object]:
    return {"app": "contentbu", "ok": True}
