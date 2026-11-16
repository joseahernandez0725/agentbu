"""FastAPI dependencies for authentication and rate limiting (capture spec).

Order of checks, everywhere: authenticate (401) -> label scope (403) -> business match
(404) -> rate limit (429) -> input validation (422) -> pipeline. The dependencies are
registered with ``dependencies=[...]`` on each protected route, so they run before the
dependencies that load the business (an unknown business with no token answers 401, not
404). FastAPI raises a dependency's exception before it reports body or path validation
errors, so 401 also wins over 422.

The path ``business_id`` is read as text here, so a malformed id is a plain 404 only
after the token has been accepted.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from contentbu.api.deps import SessionDep
from contentbu.auth.errors import AuthenticationError, ForbiddenError
from contentbu.auth.ratelimit import RateLimiter
from contentbu.auth.tokens import AuthContext, TokenRepository
from contentbu.repository import NotFoundError

AuthDependency = Callable[..., Awaitable[AuthContext]]


def bearer_token(request: Request) -> str | None:
    """The token of ``Authorization: Bearer <token>``, else ``None`` (query strings are ignored)."""
    header = request.headers.get("authorization")
    if not header:
        return None
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


async def authenticate(
    session: AsyncSession, raw: str | None, labels: Collection[str]
) -> AuthContext:
    """Verify ``raw`` and its label scope. Raises AuthenticationError (401) or ForbiddenError (403)."""
    tokens = TokenRepository(session)
    ctx = await tokens.verify(raw)
    if ctx is None:
        raise AuthenticationError()
    if ctx.label not in labels:
        raise ForbiddenError()
    await tokens.touch_last_used(ctx.token_id)
    return ctx


def require_business_token(*labels: str) -> AuthDependency:
    """Dependency for routes with ``{business_id}``: the token must belong to that business."""

    async def dependency(
        request: Request, business_id: str, session: SessionDep
    ) -> AuthContext:
        ctx = await authenticate(session, bearer_token(request), labels)
        try:
            path_id = UUID(business_id)
        except ValueError:
            raise NotFoundError("business not found") from None
        if path_id != ctx.business_id:
            raise NotFoundError("business not found")  # same answer as an unknown business
        return ctx

    return dependency


def require_token(*labels: str) -> AuthDependency:
    """Dependency for routes without a business in the path (the token decides it)."""

    async def dependency(request: Request, session: SessionDep) -> AuthContext:
        return await authenticate(session, bearer_token(request), labels)

    return dependency


def rate_limit(kind: str, auth: AuthDependency) -> Callable[..., Awaitable[None]]:
    """Dependency taking one ``kind`` slot for the authenticated token. Runs after ``auth``."""

    # ``Depends(auth)`` is a default value (evaluated here), not an annotation: with
    # ``from __future__ import annotations`` FastAPI could not resolve the local ``auth``.
    async def dependency(
        request: Request,
        session: SessionDep,
        ctx: AuthContext = Depends(auth),  # noqa: B008
    ) -> None:
        await RateLimiter(session, request.app.state.limits).check(ctx.token_id, kind)

    return dependency


# Shared instances: FastAPI caches a dependency per request by identity, so the rate-limit
# dependencies below reuse the one authentication run of the route.
PWA_AUTH = require_business_token("pwa")
PWA_CAPTURE_LIMIT = rate_limit("capture", PWA_AUTH)
PWA_GENERATION_LIMIT = rate_limit("generation", PWA_AUTH)
# The extension channel (hybrid-capture): the token alone decides the business; captures share the "capture" budget.
EXTENSION_AUTH = require_token("extension")
EXTENSION_CAPTURE_LIMIT = rate_limit("capture", EXTENSION_AUTH)
# Publishing: ``GET /api/me`` tells the PWA which business a pasted ``pwa`` token belongs to.
PWA_TOKEN_AUTH = require_token("pwa")


__all__ = [
    "AuthContext",
    "AuthDependency",
    "EXTENSION_AUTH",
    "EXTENSION_CAPTURE_LIMIT",
    "PWA_AUTH",
    "PWA_CAPTURE_LIMIT",
    "PWA_GENERATION_LIMIT",
    "PWA_TOKEN_AUTH",
    "authenticate",
    "bearer_token",
    "rate_limit",
    "require_business_token",
    "require_token",
]
