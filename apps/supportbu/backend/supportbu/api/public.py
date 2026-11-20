"""SupportBu's public routes, on the base's ``public_router``: declared-public business, App Check, the call limits per address and
per business, ``Cache-Control: no-store``, the ``public`` budget group. The mode comes only from ``ModeDep``.

* ``GET  /api/public/businesses/{id}/supportbu``: the public facts the page shows, and the mode.
* ``POST /api/public/businesses/{id}/supportbu/conversation``: one turn. Demo mode reads only the tapped choice ids; live mode reads
  the turns, calls the model once, and creates a quote request when the validated fields are complete.
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Request

from agentbu.api.deps import SessionDep
from agentbu.repository import MemoryRepository
from agentbu.tools.facts import public_facts
from agentbu.tools.public import ModeDep, public_router
from supportbu import strings
from supportbu.components import ComponentFactory
from supportbu.conversation import Turn, live_turn
from supportbu.demo import demo_turn
from supportbu.events import log_event
from supportbu.handoffs import create_request
from supportbu.limits import SupportBuLimits
from supportbu.schemas import ConversationIn, ConversationOut, PublicBusinessOut

router = public_router(tags=["supportbu"])
CONVERSATION_PATH = r"^/api/public/businesses/[^/]+/supportbu/conversation/?$"


def max_customer_turns(request: Request) -> int:
    return getattr(request.app.state.limits, "max_customer_turns", SupportBuLimits.max_customer_turns)


def _contact(profile: object) -> str:
    facts = public_facts(profile).business_facts
    return facts.get("phone") or facts.get("email") or facts.get("website") or ""


@router.get("/supportbu", response_model=PublicBusinessOut)
async def info(
    business_id: UUID, session: SessionDep, mode: ModeDep, request: Request, language: Literal["en", "es"] = "en"
) -> PublicBusinessOut:
    """The public facts in ``language``: a fact stored as "English / Spanish" is shown in one language only."""
    profile = await MemoryRepository(session).get_profile(business_id)
    facts = public_facts(profile)
    return PublicBusinessOut(
        name=facts.name,
        phone=facts.business_facts.get("phone"),
        website=facts.business_facts.get("website"),
        email=facts.business_facts.get("email"),
        services=strings.facts_in_language(facts.services, language),
        hours=strings.facts_in_language(facts.hours, language),
        areas=strings.facts_in_language(facts.areas, language),
        mode=mode,
        max_customer_turns=max_customer_turns(request),
    )


@router.post("/supportbu/conversation", response_model=ConversationOut)
async def conversation(
    business_id: UUID, body: ConversationIn, session: SessionDep, mode: ModeDep, request: Request
) -> ConversationOut:
    repo = MemoryRepository(session)
    profile = await repo.get_profile(business_id)
    max_turns = max_customer_turns(request)

    if mode == "demo":
        # No client is built, the turns' text is never read, nothing is written.
        shown = await demo_turn(body.choices, profile, body.language)
        return ConversationOut(
            reply=shown.reply, language=body.language, mode="demo", done=shown.done,
            sent=False if shown.done else None, turns_left=max_turns, options=shown.options, preview=shown.preview,
        )

    turns = [Turn(t.role, t.text) for t in body.turns]
    customer_turns = sum(t.role == "customer" for t in turns)
    if customer_turns == 0:
        name = public_facts(profile).name
        has_public = bool(public_facts(profile).values()[1:])
        key = "greeting" if has_public else "nothing_public"
        return ConversationOut(reply=strings.text(body.language, key, name=name), language=body.language, mode="live",
                               turns_left=max_turns)
    if turns[-1].role != "customer" or customer_turns > max_turns:
        raise HTTPException(status_code=422, detail="The conversation must end with the customer's message and stay within its limit.")

    factory: ComponentFactory = request.app.state.supportbu_components
    parts = await factory(repo, business_id)
    outcome = await live_turn(
        client=parts.client, reviewer=parts.reviewer, model_id=parts.model_id, profile=profile, business_id=business_id,
        language=body.language, turns=turns, max_customer_turns=max_turns,
    )
    refusals = tuple(r for r in outcome.reasons if r.startswith(("price", "private", "review", "empty")))
    if refusals:
        log_event("reply_refused", business_id, mode="live", rules=refusals)

    lang = outcome.language
    contact = strings.contact_suffix(lang, _contact(profile))
    if outcome.decision in ("handoff", "handoff_incomplete"):
        sent = await create_request(
            session, request, business_id, outcome.fields, language=lang,
            incomplete=outcome.decision == "handoff_incomplete", mode="live",
        )
        reply = strings.text(lang, "closing") if sent == "sent" else strings.text(lang, "not_sent", contact=contact)
        return ConversationOut(reply=reply, language=lang, mode="live", done=True, sent=sent == "sent", turns_left=0)  # type: ignore[arg-type]
    if outcome.decision == "wrapup":
        return ConversationOut(reply=strings.text(lang, "wrapup", contact=contact), language=lang, mode="live",  # type: ignore[arg-type]
                               done=True, sent=None, turns_left=0)
    return ConversationOut(reply=outcome.reply, language=lang, mode="live", turns_left=outcome.turns_left)  # type: ignore[arg-type]


__all__ = ["CONVERSATION_PATH", "router"]
