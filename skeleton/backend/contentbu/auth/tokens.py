"""Access tokens: format, hashing, issue, verify (capture spec, Requirement 7).

Format: ``cbt_<32 hex id>_<64 hex secret>``. The id is the primary key of the token row
(public); the secret is 256 random bits from ``secrets.token_bytes``. Only the SHA-256 of
the secret is stored. A fast hash is right here because the secret is random and long:
there is nothing to brute-force.

Verification loads the row by id, then compares hashes with ``hmac.compare_digest``. A
malformed token, an unknown id, a wrong secret and a revoked token all fail the same way
(``None``), so a caller cannot tell which case it was.

``TokenRepository`` is global by design (the token is what tells us the business), so it
lives apart from the business-scoped ``MemoryRepository``. Only ``contentbu.auth``, the
gateway and the CLI import it; the pipeline receives the resulting ``business_id`` only.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from contentbu.models import ApiToken

LABELS: tuple[str, ...] = ("mcp", "extension", "pwa")
TOKEN_RE = re.compile(r"^cbt_([0-9a-f]{32})_([0-9a-f]{64})$")
TOUCH_INTERVAL = dt.timedelta(minutes=1)


class UnknownLabelError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ParsedToken:
    token_id: UUID
    secret: str


@dataclass(frozen=True, slots=True)
class IssuedToken:
    """Returned once by :meth:`TokenRepository.issue`; the token value is never stored."""

    token_id: UUID
    business_id: UUID
    label: str
    token: str

    def __repr__(self) -> str:  # never print the secret by accident
        return f"IssuedToken(token_id={self.token_id}, label={self.label!r})"


@dataclass(frozen=True, slots=True)
class TokenInfo:
    """What ``list`` may show: never the value, never the hash."""

    token_id: UUID
    business_id: UUID
    label: str
    created_at: dt.datetime
    last_used_at: dt.datetime | None
    revoked_at: dt.datetime | None

    @property
    def status(self) -> str:
        return "revoked" if self.revoked_at is not None else "active"


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Who a verified request acts for."""

    token_id: UUID
    business_id: UUID
    label: str


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def parse_token(raw: str | None) -> ParsedToken | None:
    """The parts of a well-formed token, else ``None`` (never raises)."""
    if not isinstance(raw, str):
        return None
    match = TOKEN_RE.fullmatch(raw)
    if match is None:
        return None
    return ParsedToken(UUID(match.group(1)), match.group(2))


def build_token(token_id: UUID, secret: str) -> str:
    return f"cbt_{token_id.hex}_{secret}"


_DUMMY_HASH = hash_secret("0" * 64)


class TokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def issue(self, business_id: UUID, label: str) -> IssuedToken:
        if label not in LABELS:
            raise UnknownLabelError(f"unknown token label: {label!r}")
        secret = secrets.token_bytes(32).hex()
        row = ApiToken(
            business_id=business_id,
            label=label,
            token_hash=hash_secret(secret),
        )
        self._session.add(row)
        try:
            await self._session.flush()
            token = build_token(row.id, secret)
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return IssuedToken(row.id, business_id, label, token)

    async def get_by_id(self, token_id: UUID) -> ApiToken | None:
        """Global lookup, used only to resolve a presented token."""
        return await self._session.scalar(
            select(ApiToken)
            .where(ApiToken.id == token_id)
            .execution_options(populate_existing=True)
        )

    async def verify(self, raw: str | None) -> AuthContext | None:
        """The context of a valid, active token; ``None`` for anything else."""
        parsed = parse_token(raw)
        if parsed is None:
            return None
        row = await self.get_by_id(parsed.token_id)
        expected = row.token_hash if row is not None else _DUMMY_HASH
        matches = hmac.compare_digest(hash_secret(parsed.secret), expected)
        if row is None or not matches or row.revoked_at is not None:
            return None
        return AuthContext(row.id, row.business_id, row.label)

    async def list_for_business(self, business_id: UUID) -> list[TokenInfo]:
        """Never selects ``token_hash``, so it cannot be shown by mistake."""
        rows = await self._session.execute(
            select(
                ApiToken.id,
                ApiToken.business_id,
                ApiToken.label,
                ApiToken.created_at,
                ApiToken.last_used_at,
                ApiToken.revoked_at,
            )
            .where(ApiToken.business_id == business_id)
            .order_by(ApiToken.created_at, ApiToken.id)
        )
        return [TokenInfo(*row) for row in rows]

    async def revoke(self, token_id: UUID, now: dt.datetime | None = None) -> bool:
        """Revoke one token. Idempotent. ``False`` when no such token exists."""
        moment = now or dt.datetime.now(dt.UTC)
        try:
            exists = await self._session.scalar(
                select(ApiToken.id).where(ApiToken.id == token_id)
            )
            if exists is None:
                return False
            await self._session.execute(
                update(ApiToken)
                .where(ApiToken.id == token_id, ApiToken.revoked_at.is_(None))
                .values(revoked_at=moment)
            )
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return True

    async def touch_last_used(self, token_id: UUID, now: dt.datetime | None = None) -> None:
        """Record use, at most once per minute per token."""
        moment = now or dt.datetime.now(dt.UTC)
        try:
            await self._session.execute(
                update(ApiToken)
                .where(
                    ApiToken.id == token_id,
                    (ApiToken.last_used_at.is_(None))
                    | (ApiToken.last_used_at < moment - TOUCH_INTERVAL),
                )
                .values(last_used_at=moment)
            )
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise


__all__ = [
    "AuthContext",
    "IssuedToken",
    "LABELS",
    "ParsedToken",
    "TOKEN_RE",
    "TokenInfo",
    "TokenRepository",
    "UnknownLabelError",
    "build_token",
    "hash_secret",
    "parse_token",
]
