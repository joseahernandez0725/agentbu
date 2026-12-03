"""What the owner's routes do, as functions over a store and a few callables, so the logic is tested with no server and no database.

``store`` has the shape of the base's ``HandoffRepository``; ``get_components`` returns the model pieces (called once per request);
``take_slot`` takes one draft slot or raises the base's ``RateLimitExceeded``. A refused text is never stored and never returned: the
answer carries Rule_Names only. Nothing here logs except through ``events.log_event``.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Protocol
from uuid import UUID

from agentbu.repository import NotFoundError
from agentbu.tools.handoff import Handoff, HandoffStoreError, InvalidHandoffTransition
from reviewbu.checks import check_reply
from reviewbu.components import Components
from reviewbu.drafting import JUDGES_GROUP, call_group, draft_reply
from reviewbu.events import log_event
from reviewbu.handoffs import APP, KIND, details_of, is_ours, to_owner
from reviewbu.limits import ReviewBuLimits
from agentbu.tools.facts import public_facts
from reviewbu.language import detect
from reviewbu.tidy import tidy_draft
from reviewbu.review import clean_review, first_name_of, summary_of
from reviewbu.schemas import ApproveIn, ApproveOut, DraftIn, DraftOut, ReplyOut

SCAN_LIMIT = 500  # the newest items of a business that a purge or a count looks at


class ReplyStore(Protocol):
    async def create(self, business_id: UUID, *, app: str, kind: str, summary: str, details: Mapping[str, Any] | None = None) -> Handoff: ...
    async def get(self, business_id: UUID, handoff_id: UUID) -> Handoff: ...
    async def list(self, business_id: UUID, *, status: str | None = None, limit: int = ...) -> list[Handoff]: ...
    async def set_status(self, business_id: UUID, handoff_id: UUID, status: str) -> Handoff: ...
    async def delete(self, business_id: UUID, handoff_id: UUID) -> None: ...


class TooManyOpen(Exception):
    """The business already has the most drafts waiting (409 ``too_many_open``)."""


class ReplyConflict(Exception):
    """The item is not open any more (409 ``conflict``)."""


GetComponents = Callable[[], Awaitable[Components]]
TakeSlot = Callable[[], Awaitable[None]]


def group_for(demo: bool) -> str | None:
    """Calls for a business listed as public are counted in the judges' budget (Question 7); others have no group."""
    return JUDGES_GROUP if demo else None


async def get_ours(store: ReplyStore, business_id: UUID, item_id: UUID) -> Handoff:
    """The item, or the same "not found" as a missing id when it belongs to another app or kind."""
    item = await store.get(business_id, item_id)
    if not is_ours(item):
        raise NotFoundError("hand-off not found")
    return item


async def purge_expired(
    store: ReplyStore, business_id: UUID, *, demo_business: bool, limits: ReviewBuLimits, now: dt.datetime | None = None
) -> int:
    """Delete this app's items older than their retention (24 hours for a demo item or business, else 30 days). Returns how many."""
    moment = now or dt.datetime.now(dt.UTC)
    deleted = 0
    for item in await store.list(business_id, limit=SCAN_LIMIT):
        if not is_ours(item):
            continue
        short = demo_business or dict(item.details).get("demo") is True
        keep = dt.timedelta(hours=limits.demo_retention_hours) if short else dt.timedelta(days=limits.real_retention_days)
        if item.created_at < moment - keep:
            await store.delete(business_id, item.id)
            deleted += 1
    if deleted:
        log_event("replies_purged", business_id, count=deleted)
    return deleted


async def list_replies(
    store: ReplyStore, business_id: UUID, *, status: str | None, demo: bool, limits: ReviewBuLimits
) -> list[ReplyOut]:
    await purge_expired(store, business_id, demo_business=demo, limits=limits)
    return [to_owner(i) for i in await store.list(business_id, status=status) if is_ours(i)]


async def create_reply(
    store: ReplyStore,
    body: DraftIn,
    *,
    business_id: UUID,
    profile: Any,
    get_components: GetComponents,
    take_slot: TakeSlot,
    limits: ReviewBuLimits,
    demo: bool,
) -> DraftOut:
    """Draft (or take the owner's own text), check, and store. Refused: nothing stored, only Rule_Names answered."""
    await purge_expired(store, business_id, demo_business=demo, limits=limits)
    waiting = [i for i in await store.list(business_id, status="open", limit=SCAN_LIMIT) if is_ours(i)]
    if len(waiting) >= limits.open_max:
        raise TooManyOpen

    cleaned = clean_review(body.review)
    name = body.reviewer_name or None
    own = body.own_text is not None
    if not own:
        await take_slot()  # before any model work, whether or not the draft is later refused
    components = await get_components()

    with call_group(group_for(demo)):
        if own:
            text, language = str(body.own_text), body.language or "en"
        else:
            facts = public_facts(profile)
            expected = body.language or detect(cleaned)  # the owner's choice, else the review's own language (None when unclear)
            first = await draft_reply(
                components, profile, business_id,
                clean_review=cleaned, rating=body.rating, first_name=first_name_of(name), language=body.language,
            )
            draft, text = first, tidy_draft(first.reply, facts)
            if expected and _wrong_language(text, first.language, expected):
                # Ask once more, now told the language; the model's own language field is not trusted on its own.
                draft = await draft_reply(
                    components, profile, business_id,
                    clean_review=cleaned, rating=body.rating, first_name=first_name_of(name), language=expected,
                )
                text = tidy_draft(draft.reply, facts)
                if _wrong_language(text, draft.language, expected):
                    return _refused(business_id, expected, ("language_mismatch",))
            language = expected or draft.language
            if language is None:
                return _refused(business_id, "en", ("language_unsupported",))
        verdict = await check_reply(
            text, language=language, profile=profile, rating=body.rating, reviewer_name=name,
            reviewer=components.reviewer, business_id=business_id, max_chars=limits.reply_max_chars,
        )
    if not verdict.accepted:
        return _refused(business_id, language, verdict.rules)

    try:
        item = await store.create(
            business_id,
            app=APP,
            kind=KIND,
            summary=summary_of(cleaned, body.rating),
            details=details_of(
                review=cleaned, rating=body.rating, reviewer_name=name, draft=text, language=language, own=own, demo=demo
            ),
        )
    except HandoffStoreError:
        log_event("store_failed", business_id)
        raise
    log_event("reply_drafted", business_id, count=1)
    return DraftOut(outcome="drafted", language=language, reply=to_owner(item))  # type: ignore[arg-type]


def _wrong_language(text: str, answered: str | None, expected: str) -> bool:
    """True when the draft is not in ``expected``: the words say another language, or they are unclear and the model says another."""
    seen = detect(text)
    return seen != expected if seen is not None else answered != expected


def _refused(business_id: UUID, language: str, rules: tuple[str, ...]) -> DraftOut:
    log_event("reply_refused", business_id, rules=rules)
    return DraftOut(outcome="refused", language=language, rules=list(rules))  # type: ignore[arg-type]


async def approve_reply(
    store: ReplyStore,
    item_id: UUID,
    body: ApproveIn,
    *,
    business_id: UUID,
    profile: Any,
    get_components: GetComponents,
    limits: ReviewBuLimits,
    demo: bool,
) -> ApproveOut:
    """Check the text as it is now; only a text that passes moves the item to ``done``. The text is returned, never stored."""
    item = await get_ours(store, business_id, item_id)
    if item.status != "open":
        raise ReplyConflict
    details = dict(item.details)
    language = "es" if details.get("language") == "es" else "en"
    rating = details.get("rating") if isinstance(details.get("rating"), int) else None
    name = details.get("reviewer_name") if isinstance(details.get("reviewer_name"), str) else None
    components = await get_components()
    with call_group(group_for(demo)):
        verdict = await check_reply(
            body.text, language=language, profile=profile, rating=rating, reviewer_name=name,
            reviewer=components.reviewer, business_id=business_id, max_chars=limits.reply_max_chars,
        )
    if not verdict.accepted:
        log_event("reply_refused", business_id, rules=verdict.rules)
        return ApproveOut(outcome="refused", language=language, rules=list(verdict.rules))  # type: ignore[arg-type]
    try:
        await store.set_status(business_id, item_id, "done")
    except InvalidHandoffTransition:
        raise ReplyConflict from None
    except HandoffStoreError:
        log_event("store_failed", business_id)
        raise
    log_event("reply_approved", business_id, count=1)
    return ApproveOut(outcome="approved", language=language, text=body.text)  # type: ignore[arg-type]


async def delete_reply(store: ReplyStore, business_id: UUID, item_id: UUID) -> None:
    await get_ours(store, business_id, item_id)
    await store.delete(business_id, item_id)
    log_event("reply_deleted", business_id, count=1)


__all__ = [
    "ReplyConflict",
    "ReplyStore",
    "TooManyOpen",
    "approve_reply",
    "create_reply",
    "delete_reply",
    "get_ours",
    "group_for",
    "list_replies",
    "purge_expired",
]
