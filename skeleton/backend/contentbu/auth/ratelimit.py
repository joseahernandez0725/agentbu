"""Per-token sliding-hour rate limit, kept in the database (capture spec, Requirement 9).

``check`` serializes the calls of one token by locking its row (``FOR UPDATE``), so
counting and inserting cannot race past the limit, even across several instances. A
rejected call inserts nothing. The slot is taken (and committed) *before* any Nebius
work: a retry loop against a failing upstream is not free. Capture and generation are
counted separately.
"""

from __future__ import annotations

import datetime as dt
import math
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from contentbu.auth.errors import AuthenticationError, RateLimitExceeded
from contentbu.limits import RATE_KINDS, AppLimits
from contentbu.models import ApiToken, RateEvent

WINDOW = dt.timedelta(hours=1)
KEEP = dt.timedelta(hours=2)


class RateLimiter:
    def __init__(self, session: AsyncSession, limits: AppLimits) -> None:
        self._session = session
        self._limits = limits

    async def check(
        self, token_id: UUID, kind: str, now: dt.datetime | None = None
    ) -> None:
        """Take one slot of ``kind`` for the token, or raise :class:`RateLimitExceeded`.

        ``now`` defaults to the database clock (read after the lock is held).
        """
        if kind not in RATE_KINDS:
            raise ValueError(f"unknown rate kind: {kind!r}")
        limit = self._limits.limit_for(kind)
        session = self._session
        try:
            locked = await session.scalar(
                select(ApiToken.id).where(ApiToken.id == token_id).with_for_update()
            )
            if locked is None:
                raise AuthenticationError()
            moment = now or await session.scalar(select(func.clock_timestamp()))
            count, oldest = (
                await session.execute(
                    select(func.count(), func.min(RateEvent.created_at)).where(
                        RateEvent.token_id == token_id,
                        RateEvent.kind == kind,
                        RateEvent.created_at > moment - WINDOW,
                    )
                )
            ).one()
            if count >= limit:
                wait = (oldest + WINDOW - moment).total_seconds()
                raise RateLimitExceeded(kind, limit, math.ceil(wait))
            session.add(RateEvent(token_id=token_id, kind=kind, created_at=moment))
            await session.execute(
                delete(RateEvent).where(
                    RateEvent.token_id == token_id, RateEvent.created_at < moment - KEEP
                )
            )
            await session.commit()
        except Exception:
            await session.rollback()  # also releases the row lock
            raise


__all__ = ["KEEP", "RateLimiter", "WINDOW"]
