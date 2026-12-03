"""The owner's routes against a real database: the token check, the hand-off table, the hourly limit table, isolation by business.

These need ``TEST_DATABASE_URL`` (the base's fixtures skip without it). They are **not run on the author's computer**: they run in CI,
where the suite fails when any test is skipped. The wiring, the checks and the properties run everywhere in the other files.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import delete

from agentbu.api.app import create_app
from agentbu.auth.tokens import TokenRepository
from agentbu.components.fakes import FakeNebiusClient, FakePriceReviewer
from agentbu.models import Business, NebiusCallLog, PublicRateEvent
from agentbu.repository import BusinessProfileInput, MemoryRepository
from agentbu.tools.handoff import HandoffRepository
from app_support import PRIVATE, PUBLIC, SAFE_REPLY, components, model_reply
from reviewbu.limits import ReviewBuLimits
from reviewbu.plugin import ReviewbuPlugin

pytestmark = pytest.mark.integration
HASH_KEY = "test-hash-key-0123456789"


def make_app(session_factory, *, client=None, **limits):
    pieces = components(client or FakeNebiusClient(default=model_reply()), FakePriceReviewer())

    async def factory(repo, business_id):
        return pieces

    return create_app(session_factory, plugins=[ReviewbuPlugin(factory)], limits=ReviewBuLimits(public_ip_hash_key=HASH_KEY, **limits))


def http(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("203.0.113.7", 5000)), base_url="http://test")


async def new_business(session_factory) -> UUID:
    async with session_factory() as session:
        business, _, _ = await MemoryRepository(session).upsert_business_profile(
            "acme",
            BusinessProfileInput(
                name=f"Test Home Fixes {uuid4().hex[:8]}",
                description=PRIVATE["description"],
                audience=tuple(PRIVATE["audience"]),
                topics=tuple(PRIVATE["topics"]),
                hard_rules=tuple(PRIVATE["hard_rules"]),
                rule_data=dict(PRIVATE["rule_data"]),
                business_facts={"phone": "(555) 555-0101"},
                public_info=PUBLIC,
            ),
        )
        return business.id


async def token_for(session_factory, business_id: UUID, label: str = "pwa") -> dict[str, str]:
    async with session_factory() as session:
        return {"Authorization": f"Bearer {(await TokenRepository(session).issue(business_id, label)).token}"}


@asynccontextmanager
async def business(session_factory):
    bid = await new_business(session_factory)
    try:
        yield bid
    finally:
        async with session_factory() as session:
            await session.execute(delete(NebiusCallLog).where(NebiusCallLog.business_id == bid))
            await session.execute(delete(Business).where(Business.id == bid))  # hand-offs and tokens cascade
            await session.execute(delete(PublicRateEvent))
            await session.commit()


def url(business_id: UUID, rest: str = "") -> str:
    return f"/api/reviewbu/businesses/{business_id}/replies{rest}"


async def test_every_route_needs_the_owners_token_and_another_businesss_token_is_a_404(session_factory):
    async with business(session_factory) as one, business(session_factory) as two:
        mine, theirs = await token_for(session_factory, one), await token_for(session_factory, two)
        async with http(make_app(session_factory)) as c:
            for method, path in (("GET", url(one)), ("POST", url(one)), ("POST", url(one, f"/{uuid4()}/approve")), ("DELETE", url(one, f"/{uuid4()}"))):
                assert (await c.request(method, path, json={"review": "x", "text": "x"})).status_code == 401
            assert (await c.get(url(one), headers=mine)).status_code == 200
            assert (await c.get(url(one), headers=theirs)).status_code == 404
            mcp = await token_for(session_factory, one, "mcp")
            assert (await c.get(url(one), headers=mcp)).status_code == 403


async def test_a_draft_is_stored_as_an_open_hand_off_and_approval_moves_it_to_done(session_factory):
    async with business(session_factory) as bid:
        headers = await token_for(session_factory, bid)
        async with http(make_app(session_factory)) as c:
            made = (await c.post(url(bid), json={"review": "Great work! Call 408 555 0142.", "rating": 5}, headers=headers)).json()
            assert made["outcome"] == "drafted" and made["reply"]["draft"] == SAFE_REPLY
            item_id = UUID(made["reply"]["id"])
            async with session_factory() as session:
                stored = await HandoffRepository(session).get(bid, item_id)
            assert (stored.app, stored.kind, stored.status) == ("reviewbu", "review_reply", "open")
            assert "555" not in stored.details["review"]
            ok = (await c.post(url(bid, f"/{item_id}/approve"), json={"text": "Thank you for the 5 stars!"}, headers=headers)).json()
            assert ok["outcome"] == "approved"
            async with session_factory() as session:
                assert (await HandoffRepository(session).get(bid, item_id)).status == "done"
            assert (await c.delete(url(bid, f"/{item_id}"), headers=headers)).status_code == 204


async def test_the_hourly_draft_limit_is_per_business_counts_refused_drafts_and_spares_own_text(session_factory):
    async with business(session_factory) as one, business(session_factory) as two:
        h1, h2 = await token_for(session_factory, one), await token_for(session_factory, two)
        client = FakeNebiusClient(default=model_reply())
        async with http(make_app(session_factory, client=client, drafts_per_hour=2)) as c:
            assert (await c.post(url(one), json={"review": "a"}, headers=h1)).status_code == 200
            assert (await c.post(url(one), json={"review": "b"}, headers=h1)).status_code == 200
            third = await c.post(url(one), json={"review": "c"}, headers=h1)
            assert third.status_code == 429 and int(third.headers["retry-after"]) >= 1
            assert len(client.calls) == 2
            own = await c.post(url(one), json={"review": "d", "own_text": "Thank you for the review."}, headers=h1)
            assert own.status_code == 200 and own.json()["reply"]["own"] is True and len(client.calls) == 2
            assert (await c.post(url(two), json={"review": "e"}, headers=h2)).status_code == 200


async def test_an_item_of_another_business_or_another_app_is_a_404(session_factory):
    async with business(session_factory) as one, business(session_factory) as two:
        h1, h2 = await token_for(session_factory, one), await token_for(session_factory, two)
        async with session_factory() as session:
            foreign = await HandoffRepository(session).create(one, app="other-app", kind="review_reply", summary="x")
        async with http(make_app(session_factory)) as c:
            mine = (await c.post(url(one), json={"review": "a"}, headers=h1)).json()["reply"]["id"]
            for headers, bid, item in ((h2, two, mine), (h1, one, foreign.id)):
                assert (await c.post(url(bid, f"/{item}/approve"), json={"text": "Thanks."}, headers=headers)).status_code == 404
                assert (await c.delete(url(bid, f"/{item}"), headers=headers)).status_code == 404
            listed = (await c.get(url(one), headers=h1)).json()
            assert [r["id"] for r in listed] == [mine]
