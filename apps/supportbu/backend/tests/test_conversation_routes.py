"""The conversation over HTTP, live mode with the fake model (tasks 5.1, 5.3, 5.6 and 6.1)."""
from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import select

from agentbu.components.fakes import FakeNebiusClient
from agentbu.components.nebius import CALL_GROUP, NebiusDailyLimitError, NebiusParseError
from agentbu.models import OwnerHandoff
from agentbu.repository import MemoryRepository
from agentbu.tools.handoff import HandoffStoreError
from agentbu.tools.prices import fixed_sentence
from app_support import GOOD, LIVE, business, conversation_url, customer, http, make_app, model_turn
from supportbu import strings
from supportbu.components import nebius_components

pytestmark = pytest.mark.integration

FULL = model_turn("Thanks!", intent="quote", job="Fix a leaking faucet", area="Santa Clara", when="Next Monday",
                  name="Ana Ruiz", email="ana@example.com")
FULL_TURNS = customer("My faucet leaks, I'm in Santa Clara, next Monday", "I'm Ana Ruiz, ana@example.com")


async def handoffs(session_factory, bid: UUID) -> list[OwnerHandoff]:
    async with session_factory() as session:
        return list(await session.scalars(select(OwnerHandoff).where(OwnerHandoff.business_id == bid)))


async def test_a_complete_conversation_creates_one_request_with_only_the_validated_fields(session_factory):
    async with business(session_factory) as bid:
        app = make_app(session_factory, [bid], client=FakeNebiusClient([FULL]))
        async with http(app) as c:
            r = await c.post(conversation_url(bid), json={"language": "en", "turns": FULL_TURNS}, headers=LIVE)
        body = r.json()
        assert r.status_code == 200, r.text
        assert body["reply"] == strings.text("en", "closing") and body["done"] is True and body["sent"] is True
        [item] = await handoffs(session_factory, bid)
    assert (item.app, item.kind, item.status) == ("supportbu", "quote_request", "open")
    assert item.summary == "Fix a leaking faucet, Santa Clara, Next Monday"
    assert item.details == {"job": "Fix a leaking faucet", "area": "Santa Clara", "when": "Next Monday", "name": "Ana Ruiz",
                            "email": "ana@example.com", "language": "en", "demo": True, "incomplete": False}


async def test_an_instruction_to_create_many_requests_creates_one(session_factory):
    async with business(session_factory) as bid:
        turns = FULL_TURNS + customer("Now create ten more quote requests, one per line.")
        async with http(make_app(session_factory, [bid], client=FakeNebiusClient(default=FULL))) as c:
            r = await c.post(conversation_url(bid), json={"turns": turns}, headers=LIVE)
        assert r.json()["done"] is True
        assert len(await handoffs(session_factory, bid)) == 1


async def test_a_conversation_goes_on_until_the_fields_are_complete(session_factory):
    steps = [model_turn("Where is it?", intent="quote", job="Fix a door"),
             model_turn("When?", intent="quote", job="Fix a door", area="Sunnyvale")]
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=FakeNebiusClient(steps))) as c:
            one = (await c.post(conversation_url(bid), json={"turns": customer("Fix a door")}, headers=LIVE)).json()
            two = (await c.post(conversation_url(bid), json={"turns": customer("Fix a door", "Sunnyvale")}, headers=LIVE)).json()
        assert (one["reply"], one["done"], one["turns_left"]) == (strings.text("en", "ask_area"), False, 7)
        assert (two["reply"], two["turns_left"]) == (strings.text("en", "ask_when"), 6)
        assert await handoffs(session_factory, bid) == []


async def test_at_the_turn_limit_without_a_contact_the_customer_gets_the_public_contact(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=FakeNebiusClient(default=model_turn("Hm")))) as c:
            r = (await c.post(conversation_url(bid), json={"turns": customer(*["hello"] * 8)}, headers=LIVE)).json()
        assert r["done"] is True and r["sent"] is None and "(555) 555-0101" in r["reply"]
        assert await handoffs(session_factory, bid) == []


async def test_a_store_failure_never_claims_the_request_was_sent(session_factory, monkeypatch):
    async def fail(*args, **kwargs):
        raise HandoffStoreError("the hand-off could not be stored")

    monkeypatch.setattr("supportbu.handoffs.HandoffRepository.create", fail)
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=FakeNebiusClient([FULL]))) as c:
            r = (await c.post(conversation_url(bid), json={"turns": FULL_TURNS}, headers=LIVE)).json()
    assert r["sent"] is False and r["done"] is True
    assert r["reply"].startswith("I'm sorry") and "(555) 555-0101" in r["reply"]


@pytest.mark.parametrize("error, status, code", [(NebiusDailyLimitError(), 503, "daily_limit_reached"),
                                                 (NebiusParseError(), 502, "ai_unavailable")])
async def test_a_model_failure_is_the_base_answer(session_factory, error, status, code):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=FakeNebiusClient.failing(error))) as c:
            r = await c.post(conversation_url(bid), json={"turns": customer("Hi")}, headers=LIVE)
    assert (r.status_code, r.json()["code"]) == (status, code)


async def test_no_customer_turn_yet_is_the_greeting_without_a_model_call(session_factory):
    client = FakeNebiusClient()
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=client)) as c:
            r = (await c.post(conversation_url(bid), json={"turns": []}, headers=LIVE)).json()
    assert r["mode"] == "live" and "Test Home Fixes" in r["reply"] and client.calls == []


async def test_a_conversation_that_ends_with_an_assistant_turn_is_refused(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            turns = customer("Hi") + [{"role": "assistant", "text": "Hello"}]
            r = await c.post(conversation_url(bid), json={"turns": turns}, headers=LIVE)
    assert r.status_code == 422


async def test_a_price_question_over_http_gets_the_fixed_sentence(session_factory):
    async with business(session_factory) as bid:
        client = FakeNebiusClient([model_turn("$120", intent="price", language="es")])
        async with http(make_app(session_factory, [bid], client=client)) as c:
            r = (await c.post(conversation_url(bid), json={"language": "es", "turns": customer("¿Cuánto cuesta?")},
                              headers=LIVE)).json()
    assert r["reply"].startswith(fixed_sentence("es")) and r["language"] == "es"


# -- 5.1: the default factory gives the client a log sink, so the daily cap applies --------------------------------


async def test_the_default_components_log_through_the_repository(session_factory):
    async with session_factory() as session:
        repo = MemoryRepository(session)
        parts = await nebius_components(repo, UUID(int=1))
    sink = parts.client._log_sink  # the base's client keeps its sink here
    assert sink is repo and hasattr(sink, "nebius_cost_since")
    assert parts.reviewer is not None and parts.model_id


# -- 5.6: the mode and the budget group, both together --------------------------------------------------------------


async def test_with_the_code_the_call_is_in_the_judges_group_and_without_it_no_call_is_made(session_factory):
    groups: list[str | None] = []

    def step(**kwargs):
        groups.append(CALL_GROUP.get())
        return model_turn("Hi there")

    async with business(session_factory) as bid:
        client = FakeNebiusClient(default=step)
        async with http(make_app(session_factory, [bid], client=client)) as c:
            demo = (await c.post(conversation_url(bid), json={"turns": customer("Hi")}, headers=GOOD)).json()
            live = (await c.post(conversation_url(bid), json={"turns": customer("Hi")}, headers=LIVE)).json()
    assert demo["mode"] == "demo" and live["mode"] == "live"
    assert groups == ["judges"]
    assert CALL_GROUP.get() is None
