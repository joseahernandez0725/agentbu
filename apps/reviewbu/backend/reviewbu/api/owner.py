"""The owner's routes, behind the base's ``PWA_AUTH`` (a ``pwa`` token of that business; no new label).

Only this app's replies are listed or opened: ``HandoffRepository`` is scoped to a business, not to an app, so another app's item
answers the same "not found" as a missing one. The routes are thin: the logic is in ``reviewbu.service``. The two hand-off errors
are answered here, not by an application-wide handler (the handler registry is shared by every app on the server).
"""
from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from agentbu.api.app import json_error
from agentbu.api.deps import SessionDep
from agentbu.auth.deps import PWA_AUTH
from agentbu.repository import MemoryRepository
from agentbu.tools.handoff import HandoffRepository, HandoffStoreError
from reviewbu import service
from reviewbu.components import Components
from reviewbu.handoffs import take_draft_slot
from reviewbu.limits import ReviewBuLimits
from reviewbu.schemas import ApproveIn, ApproveOut, DraftIn, DraftOut, ReplyOut
from reviewbu.strings import STRINGS

router = APIRouter(prefix="/api/reviewbu/businesses/{business_id}", tags=["reviewbu"], dependencies=[Depends(PWA_AUTH)])


def _limits(request: Request) -> ReviewBuLimits:
    limits = request.app.state.limits
    return limits if isinstance(limits, ReviewBuLimits) else ReviewBuLimits()


def _demo(request: Request, business_id: UUID) -> bool:
    return business_id in getattr(request.app.state.limits, "public_business_ids", ())


def _error(status: int, code: str) -> JSONResponse:
    messages = {lang: STRINGS[lang][code] for lang in STRINGS}
    return json_error(status, detail=messages["en"], code=code, messages=messages)


@router.get("/replies", response_model=list[ReplyOut])
async def list_replies(
    business_id: UUID, session: SessionDep, request: Request, status: Annotated[Literal["open", "done"] | None, Query()] = None
) -> list[ReplyOut] | JSONResponse:
    try:
        return await service.list_replies(
            HandoffRepository(session), business_id, status=status, demo=_demo(request, business_id), limits=_limits(request)
        )
    except HandoffStoreError:
        return _error(503, "store_unavailable")


@router.post("/replies", response_model=DraftOut)
async def create_reply(business_id: UUID, body: DraftIn, session: SessionDep, request: Request) -> DraftOut | JSONResponse:
    limits = _limits(request)
    repo = MemoryRepository(session)
    profile = await repo.get_profile(business_id)  # NotFoundError -> the base's 404

    async def get_components() -> Components:
        return await request.app.state.reviewbu_components(repo, business_id)

    async def take_slot() -> None:
        await take_draft_slot(session, limits, business_id)

    try:
        return await service.create_reply(
            HandoffRepository(session), body, business_id=business_id, profile=profile, get_components=get_components,
            take_slot=take_slot, limits=limits, demo=_demo(request, business_id),
        )
    except service.TooManyOpen:
        return _error(409, "too_many_open")
    except HandoffStoreError:
        return _error(503, "store_unavailable")


@router.post("/replies/{item_id}/approve", response_model=ApproveOut)
async def approve_reply(
    business_id: UUID, item_id: UUID, body: ApproveIn, session: SessionDep, request: Request
) -> ApproveOut | JSONResponse:
    repo = MemoryRepository(session)
    profile = await repo.get_profile(business_id)

    async def get_components() -> Components:
        return await request.app.state.reviewbu_components(repo, business_id)

    try:
        return await service.approve_reply(
            HandoffRepository(session), item_id, body, business_id=business_id, profile=profile,
            get_components=get_components, limits=_limits(request), demo=_demo(request, business_id),
        )
    except service.ReplyConflict:
        return _error(409, "conflict")
    except HandoffStoreError:
        return _error(503, "store_unavailable")


@router.delete("/replies/{item_id}", status_code=204)
async def delete_reply(business_id: UUID, item_id: UUID, session: SessionDep) -> Response:
    try:
        await service.delete_reply(HandoffRepository(session), business_id, item_id)
    except HandoffStoreError:
        return _error(503, "store_unavailable")
    return Response(status_code=204)


__all__ = ["router"]
