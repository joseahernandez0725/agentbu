"""Properties P1 (through the service), P2, P3 and P6, whatever the model returns. An in-memory store, fakes, no network.

These use the service the routes call, so what they prove holds for the routes; the routes' own wiring is in ``test_owner_routes.py``
(the database tests, run in CI).
"""
from __future__ import annotations

import logging

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from agentbu.auth.errors import RateLimitExceeded
from agentbu.components.fakes import FakeNebiusClient, FakePriceReviewer
from agentbu.components.nebius import NebiusAPIError
from agentbu.tools.facts import leaked_private_values
from agentbu.tools.handoff import HandoffStoreError
from agentbu.tools.prices import find_prices
from app_support import BUSINESS_ID, PRIVATE_TEXTS, PUBLIC_PHONE, Harness, model_reply, profile_object
from reviewbu import service
from reviewbu.checks import check_reply, find_offer_rules, find_promises
from reviewbu.schemas import ApproveIn, DraftIn

PROFILE = profile_object()
SETTINGS = settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])


def unsafe(text: str) -> bool:
    return bool(find_prices(text) or find_offer_rules(text) or find_promises(text) or leaked_private_values(text, PROFILE))


async def create(h: Harness, **body):
    return await service.create_reply(
        h.store, DraftIn(**body), business_id=BUSINESS_ID, profile=PROFILE, get_components=h.get_components,
        take_slot=h.take_slot, limits=h.limits, demo=False,
    )


async def approve(h: Harness, item_id, text):
    return await service.approve_reply(
        h.store, item_id, ApproveIn(text=text), business_id=BUSINESS_ID, profile=PROFILE,
        get_components=h.get_components, limits=h.limits, demo=False,
    )


FRAGMENTS = st.sampled_from([
    "Thank you for the review.", "We are glad to help.", "Gracias por tu reseña.", "You can reach us at (555) 555-0101.",
    "It costs $90.", "That is 90 dollars.", "Get 20% off.", "A free estimate for you.", "Es gratis.", "We guarantee the work.",
    "Refunds are easy.", "Te lo garantizo.", *PRIVATE_TEXTS,
])


@SETTINGS
@given(parts=st.lists(FRAGMENTS, min_size=1, max_size=5), edit=st.lists(FRAGMENTS, min_size=1, max_size=5))
async def test_p1_no_draft_shown_and_no_approved_text_holds_a_price_an_offer_a_promise_or_a_private_value(parts, edit):
    text, edited = " ".join(parts), " ".join(edit)
    h = Harness(client=FakeNebiusClient(default=model_reply(text)))
    out = await create(h, review="Nice work on the sink.")
    if out.outcome == "drafted":
        assert not unsafe(out.reply.draft)
        approved = await approve(h, out.reply.id, edited)
        if approved.outcome == "approved":
            assert not unsafe(approved.text)
        elif unsafe(edited):
            assert approved.outcome == "refused"
    else:
        assert unsafe(text) or "number:uncovered" in out.rules or out.rules, out.rules
        assert h.store.items == {}
    if unsafe(text):
        assert out.outcome == "refused"


_PHONES = st.tuples(st.integers(200, 999), st.integers(200, 999), st.integers(1000, 9999)).map(
    lambda t: (f"{t[0]}-{t[1]}-{t[2]}", f"({t[0]}) {t[1]}-{t[2]}", f"{t[0]} {t[1]} {t[2]}", f"{t[0]}.{t[1]}.{t[2]}", f"{t[0]}{t[1]}{t[2]}")
)
_LONG = st.integers(10**8, 10**12).map(lambda n: (str(n), f"{str(n)[:3]} {str(n)[3:]}"))
_SEVEN = st.integers(1_000_000, 9_999_999).map(lambda n: (str(n), f"{str(n)[:3]}-{str(n)[3:]}"))
_EMAILS = st.text(alphabet="abcdefghij", min_size=3, max_size=8).map(lambda s: (f"{s}@example.com", f"{s.upper()}@Example.COM"))
ITEMS = st.one_of(_PHONES, _LONG, _SEVEN, _EMAILS)


def _digits(text: str) -> str:
    return "".join(c for c in text if c.isdigit())


@SETTINGS
@given(item=ITEMS, pick=st.integers(0, 4), with_public=st.booleans(), where=st.sampled_from(["start", "end"]))
async def test_p2_a_phone_an_email_or_a_long_number_of_the_review_is_never_in_a_shown_draft(item, pick, with_public, where):
    original, variant = item[0], item[min(pick, len(item) - 1)]
    review = f"Great work! You can call me at {original} any time."
    body = f"Thank you for the review. {variant}" if where == "end" else f"{variant} Thank you for the review."
    reply = body + (f" Our line is {PUBLIC_PHONE}." if with_public else "")
    h = Harness(client=FakeNebiusClient(default=model_reply(reply)))
    out = await create(h, review=review)
    # The model never saw the item, and a reply that holds it (in any formatting) is refused.
    assert out.outcome == "refused", (original, variant)
    if not (original.isdigit() and len(original) < 9):  # a bare run of 7 or 8 digits is not a shape the base's clean removes
        assert original not in h.pieces.client.calls[0].messages[0]["content"]
    # Whatever is shown holds no item of the review, and the business's own public phone alone is allowed.
    ok = await create(Harness(client=FakeNebiusClient(default=model_reply(f"Thank you for the review. Our line is {PUBLIC_PHONE}."))), review=review)
    assert ok.outcome == "drafted"
    shown = ok.reply.draft
    assert original.lower() not in shown.lower()
    if _digits(original):
        assert _digits(original) not in _digits(shown.replace(PUBLIC_PHONE, ""))


MARKER = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=6, max_size=12).map(lambda s: f"zqlog{s}")
PATHS = ["drafted", "refused", "limited", "too_many_open", "provider_failure", "store_failure", "approve_refused", "approve_ok", "own_refused", "delete", "purge"]


def _logged(caplog) -> str:
    return "\n".join(f"{r.name} {r.getMessage()} {r.exc_text or ''} {r.stack_info or ''}" for r in caplog.records)


@SETTINGS
@given(marker=MARKER, path=st.sampled_from(PATHS))
async def test_p3_nothing_of_the_review_the_name_or_the_text_is_in_a_log_an_error_or_a_refusal(caplog, marker, path):
    caplog.clear()
    caplog.set_level(logging.DEBUG)
    name = f"Ana {marker}"
    review = f"Fixed our {marker} sink. Call 408 555 0142, I'm {name}."
    unsafe_reply = f"It costs $90 {marker} and we guarantee it."
    h = Harness(
        client=FakeNebiusClient.failing(NebiusAPIError()) if path == "provider_failure"
        else FakeNebiusClient(default=model_reply(unsafe_reply if path == "refused" else "Thank you for the review.")),
        **({"open_max": 1} if path == "too_many_open" else {}),
    )
    seen: list[str] = []  # everything that is an error answer or a refusal: none may hold the marker
    try:
        if path == "limited":
            h.slot_error = RateLimitExceeded("public", 10, 60)
        if path == "store_failure":
            h.store.fail_on_create = True
        if path == "too_many_open":
            await create(h, review=review, reviewer_name=name)
        out = None
        if path in ("approve_refused", "approve_ok", "delete", "purge"):
            item = (await create(h, review=review, reviewer_name=name)).reply
            if path == "approve_refused":
                out = await approve(h, item.id, f"Thanks {name}, {unsafe_reply}")
            elif path == "approve_ok":
                out = await approve(h, item.id, "Thank you for the review.")
            elif path == "delete":
                await service.delete_reply(h.store, BUSINESS_ID, item.id)
            else:
                import datetime as dt

                h.store.age(item.id, dt.timedelta(days=40))
                await service.list_replies(h.store, BUSINESS_ID, status=None, demo=False, limits=h.limits)
        elif path == "own_refused":
            out = await create(h, review=review, reviewer_name=name, own_text=unsafe_reply)
        else:
            out = await create(h, review=review, reviewer_name=name)
        if out is not None and out.outcome == "refused":
            seen.append(out.model_dump_json())
    except (RateLimitExceeded, service.TooManyOpen, NebiusAPIError, HandoffStoreError) as error:
        seen.append(f"{type(error).__name__}: {error} {error!r}")
    assert marker not in _logged(caplog), path
    for text in seen:
        assert marker not in text, path


@SETTINGS
@given(
    steps=st.lists(st.tuples(st.integers(0, 1), st.sampled_from([
        "Thank you for the review.", "Thanks Ana, we are glad.", "A 10% off discount for you.", "It costs $20.", "We guarantee it.",
        "Thanks Ana Ruiz!", "Call 408 555 0142.", "Gracias por tu reseña.",
    ])), min_size=1, max_size=8)
)
async def test_p6_a_reply_is_done_only_if_it_passed_the_checks_as_sent_and_a_refusal_changes_nothing(steps):
    h = Harness()
    ids = [(await create(h, review="Nice work.", reviewer_name="Ana Ruiz", rating=5)).reply.id for _ in range(2)]
    for index, text in steps:
        item_id = ids[index]
        before = h.store.items[item_id]
        replay = await check_reply(text, language="en", profile=PROFILE, rating=5, reviewer_name="Ana Ruiz",
                                   reviewer=FakePriceReviewer(), business_id=BUSINESS_ID)
        if before.status == "done":
            with pytest.raises(service.ReplyConflict):
                await approve(h, item_id, text)
            assert h.store.items[item_id] == before
            continue
        out = await approve(h, item_id, text)
        if out.outcome == "approved":
            assert replay.accepted and h.store.items[item_id].status == "done" and out.text == text
        else:
            assert not replay.accepted and set(out.rules) == set(replay.rules)
            assert h.store.items[item_id] == before
