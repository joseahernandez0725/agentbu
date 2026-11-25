"""The tokenless, read-only owner view of the declared-public demo business: four invented requests, never database rows.

``GET /api/supportbu/businesses/{id}/demo-requests`` answers the fixed examples of ``supportbu.demo_requests``. The handler takes no
session and reads no hand-off; it makes no model call. It is not behind ``PWA_AUTH`` (a judge has no token) and it is not on the
base's ``public_router``, whose App Check the owner page cannot pass (the owner page loads no Firebase, by design). Its own gate:

1. the id must be a UUID listed in ``PUBLIC_BUSINESS_IDS``, else the same 404 as an unknown business;
2. no key for the limits: 503 ``public_closed`` (a deployment that forgot a setting answers nothing);
3. one sliding hour per address and one per business, counted apart from the other public routes (own key prefix), 429 with
   ``Retry-After``. The limiter writes only to the base's rate table.

It sets ``Cache-Control: no-store`` and reads no cookie and no ``Authorization`` header. No other method is routed (405).
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from agentbu.api.deps import SessionDep
from agentbu.auth.errors import PublicClosedError
from agentbu.repository import NotFoundError
from agentbu.tools.public import BUSINESS_SCOPE, IP_SCOPE, PublicLimiter, client_ip, keyed_hash
from supportbu.demo_requests import demo_requests
from supportbu.schemas import OwnerRequestOut

KEY_PREFIX = "supportbu-owner-demo:"


async def demo_gate(request: Request, response: Response, business_id: str, session: SessionDep) -> UUID:
    limits = request.app.state.limits
    try:
        business = UUID(business_id)
    except ValueError:
        raise NotFoundError("business not found") from None
    if business not in getattr(limits, "public_business_ids", ()):
        raise NotFoundError("business not found")
    key = getattr(limits, "public_ip_hash_key", "")
    if not key:
        raise PublicClosedError()
    limiter = PublicLimiter(session)
    await limiter.check(IP_SCOPE, keyed_hash(key, KEY_PREFIX + client_ip(request)), limits.public_per_ip_per_hour)
    await limiter.check(BUSINESS_SCOPE, keyed_hash(key, KEY_PREFIX + str(business)), limits.public_per_business_per_hour)
    response.headers["Cache-Control"] = "no-store"
    return business


router = APIRouter(prefix="/api/supportbu/businesses/{business_id}", tags=["supportbu"], dependencies=[Depends(demo_gate)])


@router.get("/demo-requests", response_model=list[OwnerRequestOut])
async def list_demo_requests(business_id: UUID) -> list[OwnerRequestOut]:
    """Invented examples only. No session, no repository, no model client."""
    return demo_requests()


__all__ = ["KEY_PREFIX", "demo_gate", "router"]
