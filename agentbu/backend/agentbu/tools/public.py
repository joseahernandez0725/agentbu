"""Public access: routes open to strangers, with the gates that make that safe.

An app mounts its public routes on :func:`public_router`. Every route of that router passes, in this order:

1. **Declared public.** The business in the path must be listed in ``AppLimits.public_business_ids`` (a deployment setting).
   Any other id, malformed or unknown, answers 404 exactly like an unknown business.
2. **Open.** No key for the limits (``PUBLIC_IP_HASH_KEY``), or no App Check gate configured while ``PUBLIC_APP_CHECK`` is
   ``required``: 503 ``public_closed``. A deployment that forgot a setting answers nothing, never an unguarded answer.
3. **App Check.** The header ``X-Firebase-AppCheck`` is verified by the gate (``app.state.app_check_gate``, an
   :class:`AppCheckGate`). A bad or missing token answers 401, and costs the sender nothing of the budgets below.
4. **Limits.** One sliding hour per address and one per business, kept in the database so every instance shares them. A call over
   a limit answers 429 with ``Retry-After``.
5. **The budget group.** Any Nebius call made while serving the request is logged and capped as ``public`` spend (see
   ``agentbu.components.nebius.CALL_GROUP``), so strangers cannot use up the owner's own daily budget.

The responses carry ``Cache-Control: no-store``, no cookie is read or set, and the owner's ``Authorization`` header is never read.
An address is stored only as a keyed hash (HMAC-SHA256 with ``PUBLIC_IP_HASH_KEY``), never as text.

The real App Check verifier needs a JWT library the base does not have; the gate is a protocol with a fake (``FakeAppCheckGate`` in
``agentbu.components.fakes``) until Team A accepts the dependency.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import logging
import math
from collections.abc import AsyncIterator
from typing import Annotated, Literal, Protocol, runtime_checkable
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from agentbu.api.deps import SessionDep
from agentbu.auth.errors import PublicClosedError, RateLimitExceeded
from agentbu.components.nebius import CALL_GROUP
from agentbu.models import PublicRateEvent
from agentbu.repository import NotFoundError

APP_CHECK_HEADER = "X-Firebase-AppCheck"
JUDGES_CODE_HEADER = "X-Judges-Code"
PUBLIC_PREFIX = "/api/public/businesses/{business_id}"
IP_SCOPE, BUSINESS_SCOPE, CODE_GUESS_SCOPE = "ip", "business", "code_guess"
WINDOW = dt.timedelta(hours=1)
KEEP = dt.timedelta(hours=2)
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")

Mode = Literal["demo", "live"]


@runtime_checkable
class AppCheckGate(Protocol):
    async def verify(self, token: str | None) -> None:
        """Return when ``token`` is a valid App Check token; raise ``AuthenticationError`` otherwise (also for ``None``)."""
        ...


def keyed_hash(key: str, value: str) -> str:
    """HMAC-SHA256 of ``value`` with ``key``, hex. What stands for an address, a business or a wrong code in the limits."""
    return hmac.new(key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def forwarded_hops(request: Request) -> list[str]:
    """The hops of ``X-Forwarded-For``, in order (the first is the oldest), empty entries dropped."""
    forwarded = request.headers.get("x-forwarded-for", "")
    return [h.strip() for h in forwarded.split(",") if h.strip()]


def _trusted_hops(request: Request) -> int:
    limits = getattr(getattr(getattr(request, "app", None), "state", None), "limits", None)
    return max(1, int(getattr(limits, "public_trusted_proxy_hops", 1)))


def client_ip(request: Request, trusted_hops: int | None = None) -> str:
    """The caller's address, from ``X-Forwarded-For`` and the number of hops the platform adds in front of the service.

    ``trusted_hops`` (default: the setting ``PUBLIC_TRUSTED_PROXY_HOPS``, 1) counts from the **end** of the header, because the
    platform's front ends append to it and a client can forge only what comes before them:

    * 1 (the default) is the last hop: what a single front end, such as Cloud Run alone, added.
    * 2 or more is the hop that many places from the end: behind Firebase Hosting, whose own server is the last hop.
    * With fewer hops than that, the first hop. With no header, the socket's address, else a fixed word.

    Trade-off: with a value above 1, a request sent straight to the service's own address (``run.app``) can put any address in
    the hops before the last, so it can choose the key of its own limit. App Check is still required on public routes, and a
    token is what a stranger cannot make, but the per-address limit is no stronger than that gate on that path.
    """
    hops = forwarded_hops(request)
    n = max(1, trusted_hops if trusted_hops is not None else _trusted_hops(request))
    if hops:
        return hops[-n] if len(hops) >= n else hops[0]
    return request.client.host if request.client else "unknown"


# Names only, never values: which headers a front end adds is what the owner needs to pick PUBLIC_TRUSTED_PROXY_HOPS.
PROXY_HEADERS = ("fastly-client-ip", "x-fah-client-ip", "x-appengine-user-ip", "x-forwarded-for")
_log = logging.getLogger("agentbu.public")
_hops_event_logged = False


def log_proxy_shape_once(request: Request) -> None:
    """Log one event per process, the first time a public route is called: how many ``X-Forwarded-For`` hops arrived and
    which of the headers in :data:`PROXY_HEADERS` were present. No address or other value is ever logged."""
    global _hops_event_logged
    if _hops_event_logged:
        return
    _hops_event_logged = True
    present = [name for name in PROXY_HEADERS if name in request.headers]
    _log.info("public.proxy_shape forwarded_hops=%d headers_present=%s", len(forwarded_hops(request)), ",".join(present) or "none")


def reset_proxy_shape_event() -> None:
    """For tests: let the next public call log the event again."""
    global _hops_event_logged
    _hops_event_logged = False


class PublicLimiter:
    """Sliding-hour limits per key, in ``public_rate_events``.

    There is no row to lock (a stranger has no token), so calls with the same key are serialized with a transaction-level advisory
    lock, taken and released inside one transaction, which also holds on a pooled connection. A rejected call inserts nothing.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def check(self, scope: str, key_hash: str, limit: int, *, now: dt.datetime | None = None) -> None:
        session = self._session
        try:
            await session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"{scope}:{key_hash}"})
            moment = now or await session.scalar(select(func.clock_timestamp()))
            count, oldest = (
                await session.execute(
                    select(func.count(), func.min(PublicRateEvent.created_at)).where(
                        PublicRateEvent.scope == scope,
                        PublicRateEvent.key_hash == key_hash,
                        PublicRateEvent.created_at > moment - WINDOW,
                    )
                )
            ).one()
            if count >= limit:
                raise RateLimitExceeded("public", limit, math.ceil((oldest + WINDOW - moment).total_seconds()))
            session.add(PublicRateEvent(scope=scope, key_hash=key_hash, created_at=moment))
            await session.execute(
                delete(PublicRateEvent).where(
                    PublicRateEvent.scope == scope,
                    PublicRateEvent.key_hash == key_hash,
                    PublicRateEvent.created_at < moment - KEEP,
                )
            )
            await session.commit()
        except Exception:
            await session.rollback()  # also releases the advisory lock
            raise


    async def retry_after(self, scope: str, key_hash: str, limit: int) -> int:
        """Seconds until a call would be accepted: 0 when the key is under ``limit`` now. Reads only; records nothing."""
        moment = await self._session.scalar(select(func.clock_timestamp()))
        count, oldest = (
            await self._session.execute(
                select(func.count(), func.min(PublicRateEvent.created_at)).where(
                    PublicRateEvent.scope == scope,
                    PublicRateEvent.key_hash == key_hash,
                    PublicRateEvent.created_at > moment - WINDOW,
                )
            )
        ).one()
        await self._session.rollback()  # a read: end the transaction
        if count < limit:
            return 0
        return max(1, math.ceil((oldest + WINDOW - moment).total_seconds()))


def code_matches(code: str | None, hashes: tuple[str, ...]) -> bool:
    """True when the SHA-256 of ``code`` is one of ``hashes`` (hex). Constant-time per hash; no code and no hashes never match."""
    if not code or not hashes:
        return False
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
    matched = False
    for known in hashes:
        matched |= hmac.compare_digest(digest, known.lower())
    return matched


async def judges_mode(request: Request, session: SessionDep) -> AsyncIterator[Mode]:
    """``live`` when the request carries a valid judges' code, else ``demo``. The one place the mode is decided.

    * Without the header, or when the deployment has no code hashes or no key for the limits, the mode is ``demo`` and nothing is
      counted.
    * A **wrong** code is recorded against the address (``JUDGES_GUESSES_PER_HOUR`` per sliding hour). Once an address has used
      its guesses, every further attempt from it answers 429, even with the right code, so the number of guesses is bounded.
    * With a valid code the request's budget group is ``judges`` (its own daily cap, on top of the global one), reset when the
      request ends. The code is compared as a hash and never logged.
    """
    limits = request.app.state.limits
    code = request.headers.get(JUDGES_CODE_HEADER)
    live = False
    if code and limits.judges_code_hashes and limits.public_ip_hash_key:
        guess_key = keyed_hash(limits.public_ip_hash_key, client_ip(request))
        limiter = PublicLimiter(session)
        wait = await limiter.retry_after(CODE_GUESS_SCOPE, guess_key, limits.judges_guesses_per_hour)
        if wait:
            raise RateLimitExceeded("public", limits.judges_guesses_per_hour, wait)
        live = code_matches(code, limits.judges_code_hashes)
        if not live:
            await limiter.check(CODE_GUESS_SCOPE, guess_key, limits.judges_guesses_per_hour)
    token = CALL_GROUP.set("judges") if live else None
    try:
        yield "live" if live else "demo"
    finally:
        if token is not None:
            CALL_GROUP.reset(token)


ModeDep = Annotated[Mode, Depends(judges_mode)]


def check_public_settings(settings: object) -> None:
    """Refuse a start that would leave the public gate off on a database that is not local."""
    if getattr(settings, "PUBLIC_APP_CHECK", "required") != "off":
        return
    host = make_url(getattr(settings, "DATABASE_URL")).host
    if host not in LOCAL_HOSTS:
        raise RuntimeError("PUBLIC_APP_CHECK=off is only allowed with a local database")


async def _app_check(request: Request, limits: object) -> None:
    if getattr(limits, "public_app_check", "required") == "off":
        return
    gate: AppCheckGate | None = getattr(request.app.state, "app_check_gate", None)
    if gate is None:
        raise PublicClosedError()
    await gate.verify(request.headers.get(APP_CHECK_HEADER))


async def public_gate(
    request: Request, response: Response, business_id: str, session: SessionDep
) -> AsyncIterator[UUID]:
    """The gates of every public route (see the module docstring). Yields the business id of the path.

    A dependency with ``yield`` so the budget group is set for the request and reset when it ends.
    """
    limits = request.app.state.limits
    log_proxy_shape_once(request)
    try:
        business = UUID(business_id)
    except ValueError:
        raise NotFoundError("business not found") from None
    if business not in getattr(limits, "public_business_ids", ()):
        raise NotFoundError("business not found")
    key = getattr(limits, "public_ip_hash_key", "")
    if not key:
        raise PublicClosedError()
    await _app_check(request, limits)
    limiter = PublicLimiter(session)
    await limiter.check(IP_SCOPE, keyed_hash(key, client_ip(request)), limits.public_per_ip_per_hour)
    await limiter.check(BUSINESS_SCOPE, keyed_hash(key, str(business)), limits.public_per_business_per_hour)
    response.headers["Cache-Control"] = "no-store"
    token = CALL_GROUP.set("public")  # the dependency and the handler run in the request's own task: the handler sees it
    try:
        yield business
    finally:
        CALL_GROUP.reset(token)


def public_router(**kwargs: object) -> APIRouter:
    """A router for routes open to strangers, mounted at ``/api/public/businesses/{business_id}``.

    Every route on it passes :func:`public_gate`; an app cannot add one that skips it. The business id is read by the handler
    as ``business_id: UUID`` like any other route.
    """
    return APIRouter(prefix=PUBLIC_PREFIX, dependencies=[Depends(public_gate)], **kwargs)  # type: ignore[arg-type]


__all__ = [
    "APP_CHECK_HEADER",
    "AppCheckGate",
    "JUDGES_CODE_HEADER",
    "Mode",
    "ModeDep",
    "PUBLIC_PREFIX",
    "PublicLimiter",
    "check_public_settings",
    "client_ip",
    "code_matches",
    "forwarded_hops",
    "log_proxy_shape_once",
    "reset_proxy_shape_event",
    "judges_mode",
    "keyed_hash",
    "public_gate",
    "public_router",
]
