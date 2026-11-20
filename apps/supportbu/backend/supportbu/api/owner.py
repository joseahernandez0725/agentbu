"""The owner's view of the quote requests, behind the base's ``PWA_AUTH`` (a ``pwa`` token of that business; no new label).

Only this app's quote requests are listed or opened: ``HandoffRepository`` is scoped to a business, not to an app, so another app's
item answers the same "not found" as a missing one. The list spends no model budget. Expired requests are purged before the list:
24 hours for a demo (declared-public) business, 30 days for a real one.
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from agentbu.api.deps import SessionDep
from agentbu.auth.deps import PWA_AUTH
from agentbu.tools.handoff import HandoffRepository
from supportbu.handoffs import get_ours, is_ours, to_owner
from supportbu.retention import purge_expired
from supportbu.schemas import OwnerRequestOut

router = APIRouter(prefix="/api/supportbu/businesses/{business_id}", tags=["supportbu"], dependencies=[Depends(PWA_AUTH)])


@router.get("/requests", response_model=list[OwnerRequestOut])
async def list_requests(
    business_id: UUID, session: SessionDep, request: Request, status: Literal["open", "seen", "done"] | None = None
) -> list[OwnerRequestOut]:
    demo = business_id in getattr(request.app.state.limits, "public_business_ids", ())
    await purge_expired(session, business_id, demo_business=demo)
    items = await HandoffRepository(session).list(business_id, status=status)
    return [to_owner(item) for item in items if is_ours(item)]


@router.get("/requests/{handoff_id}", response_model=OwnerRequestOut)
async def get_request(business_id: UUID, handoff_id: UUID, session: SessionDep) -> OwnerRequestOut:
    return to_owner(await get_ours(session, business_id, handoff_id))


async def _move(session, business_id: UUID, handoff_id: UUID, status: str) -> OwnerRequestOut:
    await get_ours(session, business_id, handoff_id)
    return to_owner(await HandoffRepository(session).set_status(business_id, handoff_id, status))


@router.post("/requests/{handoff_id}/seen", response_model=OwnerRequestOut)
async def mark_seen(business_id: UUID, handoff_id: UUID, session: SessionDep) -> OwnerRequestOut:
    return await _move(session, business_id, handoff_id, "seen")


@router.post("/requests/{handoff_id}/done", response_model=OwnerRequestOut)
async def mark_done(business_id: UUID, handoff_id: UUID, session: SessionDep) -> OwnerRequestOut:
    return await _move(session, business_id, handoff_id, "done")


__all__ = ["router"]
