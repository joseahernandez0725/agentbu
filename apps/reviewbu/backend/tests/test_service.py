"""The service the routes call (Requirements 5 to 11), over an in-memory store and fakes: no database, no network."""
from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest

from agentbu.auth.errors import RateLimitExceeded
from agentbu.components.fakes import FakeNebiusClient, FakePriceReviewer
from agentbu.components.nebius import NebiusAPIError, NebiusDailyLimitError
from agentbu.repository import NotFoundError
from app_support import BUSINESS_ID, SAFE_REPLY, Harness, model_reply, profile_object
from reviewbu import service
from reviewbu.schemas import ApproveIn, DraftIn

PROFILE = profile_object()
REVIEW = "Great job on our kitchen sink! Call me at 408 555 0142. Does a visit cost much? I'm Ana Ruiz."


async def create(h: Harness, *, demo: bool = False, business_id=BUSINESS_ID, **body):
    body.setdefault("review", REVIEW)
    return await service.create_reply(
        h.store, DraftIn(**body), business_id=business_id, profile=PROFILE, get_components=h.get_components,
        take_slot=h.take_slot, limits=h.limits, demo=demo,
    )


async def approve(h: Harness, item_id, text, *, business_id=BUSINESS_ID):
    return await service.approve_reply(
        h.store, item_id, ApproveIn(text=text), business_id=business_id, profile=PROFILE,
        get_components=h.get_components, limits=h.limits, demo=False,
    )


async def test_a_draft_is_stored_open_with_the_cleaned_review_and_no_private_item():
    h = Harness()
    out = await create(h, rating=5, reviewer_name="Ana Ruiz")
    assert out.outcome == "drafted" and out.language == "en"
    assert out.reply.status == "open" and out.reply.draft == SAFE_REPLY and out.reply.rating == 5
    stored = next(iter(h.store.items.values()))
    assert stored.app == "reviewbu" and stored.kind == "review_reply"
    assert "555" not in stored.details["review"] and "[removed]" in stored.details["review"]
    assert set(stored.details) == {"review", "rating", "reviewer_name", "draft", "language", "own", "demo"}
    assert stored.summary.startswith("5 stars: ") and len(stored.summary) <= 120
    assert h.slots == 1


async def test_the_model_gets_the_cleaned_review_the_first_name_and_the_right_call_settings():
    h = Harness()
    await create(h, rating=4, reviewer_name="Ana Ruiz")
    (call,) = h.pieces.client.calls
    content = call.messages[0]["content"]
    assert call.purpose == "review_reply" and call.model_id == "fake/model" and call.max_tokens == 400
    assert "0142" not in content and "first name: Ana\n" in content and "stars: 4" in content


async def test_a_refused_draft_is_not_stored_and_answers_rule_names_only():
    h = Harness(client=FakeNebiusClient(default=model_reply("It costs $90 and we guarantee it.")))
    out = await create(h)
    assert out.outcome == "refused" and out.reply is None
    assert any(r.startswith("price:") for r in out.rules) and "promise:guarantee" in out.rules
    assert h.store.items == {}
    assert "90" not in out.model_dump_json()


async def test_the_owners_language_wins_then_the_models_then_an_unsupported_one_is_refused():
    h = Harness(client=FakeNebiusClient(default=model_reply(SAFE_REPLY, language="es")))
    assert (await create(h, review="Ana")).language == "es"  # an unclear review: the model's language stands
    assert (await create(h, language="en")).language == "en"
    h2 = Harness(client=FakeNebiusClient(default=model_reply(SAFE_REPLY, language="fr")))
    out = await create(h2, review="Ana")  # nothing says which language: the model's "fr" is unsupported
    assert out.outcome == "refused" and out.rules == ["language_unsupported"] and h2.store.items == {}
    assert (await create(h2)).language == "en"  # an English review and an English text: the words decide, not the model's field
    wrong = await create(h2, review="Ana", language="es")  # the owner chose Spanish and the text is English
    assert wrong.outcome == "refused" and wrong.rules == ["language_mismatch"]


async def test_own_text_makes_no_draft_call_takes_no_slot_and_is_checked_like_a_draft():
    h = Harness()
    out = await create(h, own_text="Thanks for the review. Call us at (555) 555-0101.")
    assert out.outcome == "drafted" and out.reply.own is True
    assert h.pieces.client.calls == [] and h.slots == 0
    bad = await create(h, own_text="Come back for a free estimate.")
    assert bad.outcome == "refused" and "offer:free_service" in bad.rules and len(h.store.items) == 1


async def test_the_slot_is_taken_before_the_model_and_a_limit_stops_the_call():
    h = Harness()
    h.slot_error = RateLimitExceeded("public", 10, 120)
    with pytest.raises(RateLimitExceeded):
        await create(h)
    assert h.pieces.client.calls == [] and h.store.items == {}


async def test_the_open_cap_stops_the_next_draft_and_counts_own_text():
    h = Harness(open_max=2)
    await create(h)
    await create(h, own_text="Thank you for your review.")
    with pytest.raises(service.TooManyOpen):
        await create(h)
    assert len(h.store.items) == 2


async def test_model_failures_raise_the_bases_errors_and_store_nothing():
    for error in (NebiusAPIError(), NebiusDailyLimitError()):
        h = Harness(client=FakeNebiusClient.failing(error))
        with pytest.raises(type(error)):
            await create(h)
        assert h.store.items == {}


async def test_approval_rechecks_the_edited_text_and_only_a_passing_one_moves_to_done():
    h = Harness()
    item = (await create(h, rating=5, reviewer_name="Ana Ruiz")).reply
    refused = await approve(h, item.id, "Thanks Ana Ruiz! A 10% off discount awaits.")
    assert refused.outcome == "refused" and refused.text is None
    assert {"offer:discount", "name:full"} <= set(refused.rules)
    assert h.store.items[item.id].status == "open" and h.store.items[item.id].details["draft"] == SAFE_REPLY
    ok = await approve(h, item.id, "Thank you, Ana, for the 5 stars!")
    assert ok.outcome == "approved" and ok.text == "Thank you, Ana, for the 5 stars!"
    assert h.store.items[item.id].status == "done"
    assert "5 stars" not in str(h.store.items[item.id].details)  # the approved text is not stored
    with pytest.raises(service.ReplyConflict):
        await approve(h, item.id, "Thank you again.")


async def test_the_list_shows_the_draft_only_while_open_and_filters_by_status():
    h = Harness()
    first = (await create(h)).reply
    await create(h)
    await approve(h, first.id, "Thank you for the review.")
    everything = await service.list_replies(h.store, BUSINESS_ID, status=None, demo=False, limits=h.limits)
    done = await service.list_replies(h.store, BUSINESS_ID, status="done", demo=False, limits=h.limits)
    assert len(everything) == 2 and [r.id for r in done] == [first.id] and done[0].draft is None
    assert all(r.draft for r in everything if r.status == "open")


async def test_other_businesses_apps_and_kinds_answer_not_found():
    h = Harness()
    mine = (await create(h)).reply
    other = uuid4()
    foreign = await h.store.create(BUSINESS_ID, app="other-app", kind="review_reply", summary="x")
    kind = await h.store.create(BUSINESS_ID, app="reviewbu", kind="other_kind", summary="x")
    for item_id, business in ((mine.id, other), (foreign.id, BUSINESS_ID), (kind.id, BUSINESS_ID), (uuid4(), BUSINESS_ID)):
        with pytest.raises(NotFoundError):
            await service.delete_reply(h.store, business, item_id)
        with pytest.raises(NotFoundError):
            await approve(h, item_id, "Thank you.", business_id=business)
    assert len(await service.list_replies(h.store, BUSINESS_ID, status=None, demo=False, limits=h.limits)) == 1


async def test_delete_removes_one_item():
    h = Harness()
    item = (await create(h)).reply
    await service.delete_reply(h.store, BUSINESS_ID, item.id)
    assert h.store.items == {}


async def test_retention_is_24_hours_for_demo_and_30_days_for_a_real_business():
    h = Harness()
    real = (await create(h)).reply
    demo = (await create(h, demo=True)).reply
    h.store.age(real.id, dt.timedelta(days=29))
    h.store.age(demo.id, dt.timedelta(hours=25))
    left = await service.list_replies(h.store, BUSINESS_ID, status=None, demo=False, limits=h.limits)
    assert [r.id for r in left] == [real.id]
    h.store.age(real.id, dt.timedelta(days=2))
    assert await service.list_replies(h.store, BUSINESS_ID, status=None, demo=False, limits=h.limits) == []
    listed = (await create(h)).reply
    h.store.age(listed.id, dt.timedelta(hours=25))
    assert await service.list_replies(h.store, BUSINESS_ID, status=None, demo=True, limits=h.limits) == []


async def test_a_store_failure_is_raised_and_nothing_is_kept():
    from agentbu.tools.handoff import HandoffStoreError

    h = Harness()
    h.store.fail_on_create = True
    with pytest.raises(HandoffStoreError):
        await create(h)


async def test_a_listed_business_runs_its_calls_in_the_judges_group_and_the_group_is_put_back():
    from agentbu.components.nebius import CALL_GROUP

    seen = []

    def spy(**kwargs):
        seen.append(CALL_GROUP.get())
        return model_reply()

    reviewer = FakePriceReviewer()
    h = Harness(client=FakeNebiusClient(default=spy), reviewer=reviewer)
    await create(h, demo=True)
    await create(h, demo=False)
    assert seen == ["judges", None] and CALL_GROUP.get() is None
