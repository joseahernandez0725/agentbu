"""FastAPI dependencies of the base: DB session and the business-scoped repository.

The application factory (:func:`agentbu.api.app.create_app`) stores two things on ``app.state`` that these read:
``session_factory`` (an ``async_sessionmaker``; tests point it at the test DB) and ``limits``. An app adds its own
dependencies (pipeline components, style pack) in its own package.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agentbu.media.store import build_photo_store
from agentbu.repository import MemoryRepository


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_repo(business_id: UUID, session: SessionDep, request: Request) -> MemoryRepository:
    """Repository for the business in the path.

    Verifies the business exists first, so every route returns 404 for an
    unknown business (including list routes, which would otherwise answer ``[]``).
    """
    repo = MemoryRepository(session, build_photo_store(request.app.state.limits.photo_store, session))
    await repo.get_business(business_id)  # NotFoundError -> 404
    return repo


RepoDep = Annotated[MemoryRepository, Depends(get_repo)]

__all__ = ["RepoDep", "SessionDep", "get_repo", "get_session"]
