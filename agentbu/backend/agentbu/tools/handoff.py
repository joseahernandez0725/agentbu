"""The owner hand-off: an item an app leaves for the owner to see and act on.

A quote request to call back, a post waiting for approval. The app chooses the ``kind`` and what goes in ``details``; the base
keeps the item, scoped to one business, with a small status machine: ``open`` -> ``seen`` -> ``done`` (or ``open`` -> ``done``).

**Nothing about the customer is ever written to a log.** ``details`` and ``summary`` may hold what a customer typed, so this module
has no logging call at all, a ``Handoff`` hides them from ``repr``, and a failure of the database is re-raised as a plain
``HandoffStoreError`` that carries no parameter (a driver error prints the values it was given). A test reads this module's syntax
tree and fails if it ever uses ``logging`` or ``print``.

The base adds no routes for hand-offs: an app exposes them behind its own authentication.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from agentbu.models import Business, OwnerHandoff
from agentbu.repository import NotFoundError

STATUSES: tuple[str, ...] = ("open", "seen", "done")
_ALLOWED: dict[str, frozenset[str]] = {
    "open": frozenset({"seen", "done"}),
    "seen": frozenset({"done"}),
    "done": frozenset(),
}
DEFAULT_LIST_LIMIT = 100


class InvalidHandoffTransition(ValueError):
    """The status change is not allowed. Carries the two statuses only."""

    def __init__(self, current: str, wanted: str) -> None:
        super().__init__(f"a hand-off cannot go from {current!r} to {wanted!r}")
        self.current = current
        self.wanted = wanted


class HandoffStoreError(RuntimeError):
    """The database refused the operation. The message never carries a value of the hand-off."""


@dataclass(frozen=True)
class Handoff:
    """One item for the owner. ``repr`` shows ids, app, kind and status; never the summary or the details."""

    id: UUID
    business_id: UUID
    app: str
    kind: str
    status: str
    summary: str = field(repr=False)
    details: Mapping[str, Any] = field(repr=False)
    created_at: dt.datetime = field(repr=False)
    updated_at: dt.datetime = field(repr=False)


def _to_handoff(row: OwnerHandoff) -> Handoff:
    return Handoff(
        id=row.id,
        business_id=row.business_id,
        app=row.app,
        kind=row.kind,
        status=row.status,
        summary=row.summary,
        details=dict(row.details or {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class HandoffRepository:
    """Business-scoped hand-offs. Every method takes a ``business_id``; another business's item is "not found"."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        business_id: UUID,
        *,
        app: str,
        kind: str,
        summary: str,
        details: Mapping[str, Any] | None = None,
    ) -> Handoff:
        if not app.strip() or not kind.strip() or not summary.strip():
            raise ValueError("a hand-off needs an app, a kind and a summary")
        try:
            if await self._session.scalar(select(Business.id).where(Business.id == business_id)) is None:
                raise NotFoundError("business not found")
            row = OwnerHandoff(
                business_id=business_id, app=app.strip(), kind=kind.strip(), summary=summary.strip(), details=dict(details or {})
            )
            self._session.add(row)
            await self._session.commit()
            await self._session.refresh(row)
            return _to_handoff(row)
        except NotFoundError:
            await self._session.rollback()
            raise
        except SQLAlchemyError:
            await self._session.rollback()
            raise HandoffStoreError("the hand-off could not be stored") from None

    async def get(self, business_id: UUID, handoff_id: UUID) -> Handoff:
        return _to_handoff(await self._row(business_id, handoff_id))

    async def list(
        self, business_id: UUID, *, status: str | None = None, limit: int = DEFAULT_LIST_LIMIT
    ) -> list[Handoff]:
        """The business's hand-offs, newest first, optionally only those in ``status``."""
        if status is not None and status not in STATUSES:
            raise ValueError("unknown hand-off status")
        query = select(OwnerHandoff).where(OwnerHandoff.business_id == business_id)
        if status is not None:
            query = query.where(OwnerHandoff.status == status)
        rows = await self._session.scalars(
            query.order_by(OwnerHandoff.created_at.desc(), OwnerHandoff.id).limit(limit).execution_options(populate_existing=True)
        )
        return [_to_handoff(r) for r in rows]

    async def set_status(self, business_id: UUID, handoff_id: UUID, status: str) -> Handoff:
        if status not in STATUSES:
            raise ValueError("unknown hand-off status")
        try:
            row = await self._row(business_id, handoff_id)
            if status not in _ALLOWED[row.status]:
                raise InvalidHandoffTransition(row.status, status)
            row.status = status
            await self._session.commit()
            await self._session.refresh(row)
            return _to_handoff(row)
        except (NotFoundError, InvalidHandoffTransition):
            await self._session.rollback()
            raise
        except SQLAlchemyError:
            await self._session.rollback()
            raise HandoffStoreError("the hand-off could not be updated") from None

    async def delete(self, business_id: UUID, handoff_id: UUID) -> None:
        """Remove one hand-off (a retention rule is a loop over this; none exists yet)."""
        try:
            await self._row(business_id, handoff_id)
            await self._session.execute(
                delete(OwnerHandoff).where(OwnerHandoff.id == handoff_id, OwnerHandoff.business_id == business_id)
            )
            await self._session.commit()
        except NotFoundError:
            await self._session.rollback()
            raise
        except SQLAlchemyError:
            await self._session.rollback()
            raise HandoffStoreError("the hand-off could not be deleted") from None

    async def _row(self, business_id: UUID, handoff_id: UUID) -> OwnerHandoff:
        row = await self._session.scalar(
            select(OwnerHandoff)
            .where(OwnerHandoff.id == handoff_id, OwnerHandoff.business_id == business_id)
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise NotFoundError("hand-off not found")
        return row


__all__ = [
    "DEFAULT_LIST_LIMIT",
    "Handoff",
    "HandoffRepository",
    "HandoffStoreError",
    "InvalidHandoffTransition",
    "STATUSES",
]
