"""Demo mode (Requirements 10.2, 12): no model, no free text, no row. Properties P7 and P11."""
from __future__ import annotations

import logging

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import func, select

from agentbu.components.fakes import FakeNebiusClient
from agentbu.models import NebiusCallLog, OwnerHandoff
from agentbu.tools.prices import find_prices, fixed_sentence
from app_support import GOOD, JUDGES_CODE, business, conversation_url, http, make_app, model_turn, profile_object
from supportbu import strings
from supportbu.demo import MENU, STEP_IDS, demo_turn

# -- the script, without a database ------------------------------------------------


@pytest.mark.parametrize("language", ["en", "es"])
async def test_the_full_tap_through(language):
    profile = profile_object()
    first = await demo_turn([], profile, language)
    assert [o.id for o in first.options] == list(MENU) and "Test Home Fixes" in first.reply
    services = await demo_turn(["services"], profile, language)
    assert "Gutter cleaning" in services.reply and "Sunnyvale" in services.reply
    hours = await demo_turn(["services", "hours"], profile, language)
    assert "Monday to Friday" in hours.reply
    contact = await demo_turn(["contact"], profile, language)
    assert "(555) 555-0101" in contact.reply
    price = await demo_turn(["price"], profile, language)
    assert price.reply.startswith(fixed_sentence(language)) and not find_prices(price.reply)
    path = ["price", "quote"]
    expected_questions = ["ask_job", "ask_area", "ask_when", "ask_name", "ask_contact"]
    for step, key in zip(["job:1", "area:2", "when:3", "name:1", "contact:1"], expected_questions, strict=True):
        shown = await demo_turn(path, profile, language)
        assert shown.reply == strings.text(language, key) and not shown.done
        assert step in {o.id for o in shown.options}
        path.append(step)
    end = await demo_turn(path, profile, language)
    assert end.done and end.preview is not None and end.options == []
    assert end.preview.demo is True and end.preview.contact == "alex@example.com"
    assert end.reply.startswith(strings.text(language, "closing"))


async def test_no_public_lines_give_the_unknown_sentence_and_unknown_ids_are_ignored():
    empty = profile_object(public_info={}, business_facts={})
    assert (await demo_turn(["services"], empty, "en")).reply == strings.text("en", "unknown")
    assert (await demo_turn(["contact"], empty, "es")).reply == strings.text("es", "unknown")
    assert (await demo_turn(["nonsense", "hours"], profile_object(), "en")).reply.startswith("Hours:")
    assert (await demo_turn(["nonsense"], profile_object(), "en")).options[0].id == "services"
    assert set(STEP_IDS) >= {"job:1", "contact:1"}


async def test_a_public_line_with_a_price_is_refused_even_in_the_demo():
    priced = profile_object(public_info={"services": ["Gutter cleaning from $50"], "hours": [], "areas": []})
    shown = await demo_turn(["services"], priced, "en")
    assert shown.reply == fixed_sentence("en") and shown.reasons


# -- Properties over HTTP --------------------------------------------------------------

_typed = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), min_size=1, max_size=200).map(lambda s: "zqdemo" + s)
_choices = st.lists(st.sampled_from([*MENU, *sorted(STEP_IDS), "unknown-id"]), max_size=8)


async def _counts(session_factory, bid):
    async with session_factory() as session:
        handoffs = await session.scalar(select(func.count()).select_from(OwnerHandoff).where(OwnerHandoff.business_id == bid))
        calls = await session.scalar(select(func.count()).select_from(NebiusCallLog).where(NebiusCallLog.business_id == bid))
    return handoffs, calls


# Property P7 (required): demo mode reads no free text, writes nothing, calls no model, logs nothing typed.
@pytest.mark.integration
@settings(max_examples=20, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(typed=_typed, choices=_choices, role=st.sampled_from(["customer", "assistant"]))
async def test_p7_demo_mode_touches_nothing(session_factory, caplog, typed, choices, role):
    caplog.clear()
    caplog.set_level(logging.DEBUG)
    full = model_turn("Thanks", intent="quote", job="x job", area="Santa Clara", when="soon", name="Ana", email="a@b.io")
    client = FakeNebiusClient(default=full)
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=client)) as c:
            r = await c.post(conversation_url(bid), json={"turns": [{"role": role, "text": typed[:500]}], "choices": choices},
                             headers=GOOD)
        assert r.status_code == 200, r.text[:200]
        assert r.json()["mode"] == "demo"
        assert typed not in r.text and "zqdemo" not in r.text
        assert await _counts(session_factory, bid) == (0, 0)
    assert client.calls == []
    assert "zqdemo" not in "\n".join(rec.getMessage() for rec in caplog.records)


# Property P11 (required): with no valid judges' code, no model call is made.
@pytest.mark.integration
@settings(max_examples=15, deadline=None)
@given(case=st.sampled_from(["missing", "wrong", "no_hashes_configured", "empty"]), wrong=st.text(min_size=1, max_size=30))
async def test_p11_without_a_valid_code_no_model_call(session_factory, case, wrong):
    client = FakeNebiusClient(default=model_turn("Hi"))
    headers = dict(GOOD)
    overrides = {}
    if case == "wrong":
        headers["X-Judges-Code"] = "zz" + "".join(ch for ch in wrong if ch.isascii() and ch.isprintable()) or "zz"
    elif case == "no_hashes_configured":
        headers["X-Judges-Code"] = JUDGES_CODE
        overrides["judges_code_hashes"] = ()
    elif case == "empty":
        headers["X-Judges-Code"] = ""
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=client, **overrides)) as c:
            r = await c.post(conversation_url(bid), json={"turns": [{"role": "customer", "text": "Hi"}]}, headers=headers)
        assert r.status_code == 200 and r.json()["mode"] == "demo"
        assert await _counts(session_factory, bid) == (0, 0)
    assert client.calls == []
