"""The owner's routes over HTTP with the authentication, the session and the store replaced by fakes (no database).

This proves the wiring: paths, bodies, status codes, the shape of every answer, the errors the app answers itself. What needs a real
database (the token check, the hourly limit table, isolation by business in SQL) is in ``test_owner_routes_db.py``, which runs in CI.
"""
from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI

from agentbu.api.app import create_app
from agentbu.api.deps import get_session
from agentbu.auth.deps import PWA_AUTH
from agentbu.auth.errors import RateLimitExceeded
from agentbu.components.fakes import FakeNebiusClient, FakePriceReviewer
from app_support import BUSINESS_ID, SAFE_REPLY, MemoryStore, components, model_reply, profile_object
from reviewbu.api import owner
from reviewbu.limits import ReviewBuLimits
from reviewbu.plugin import ReviewbuPlugin

BASE = f"/api/reviewbu/businesses/{BUSINESS_ID}"


class _Repo:
    def __init__(self, session): ...

    async def get_profile(self, business_id):
        return profile_object()


@pytest.fixture
def world(monkeypatch):
    store = MemoryStore()
    state = {"slots": 0, "slot_error": None}

    async def take_slot(session, limits, business_id):
        if state["slot_error"]:
            raise state["slot_error"]
        state["slots"] += 1

    monkeypatch.setattr(owner, "HandoffRepository", lambda session: store)
    monkeypatch.setattr(owner, "MemoryRepository", _Repo)
    monkeypatch.setattr(owner, "take_draft_slot", take_slot)

    def build(client=None, reviewer=None, **limits):
        pieces = components(client or FakeNebiusClient(default=model_reply()), reviewer or FakePriceReviewer())

        async def factory(repo, business_id):
            return pieces

        app: FastAPI = create_app(None, plugins=[ReviewbuPlugin(factory)], limits=ReviewBuLimits(**limits))  # type: ignore[arg-type]

        async def no_auth():
            return None

        async def no_session():
            yield None

        app.dependency_overrides[PWA_AUTH] = no_auth
        app.dependency_overrides[get_session] = no_session
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    return store, state, build


async def test_draft_list_approve_delete_end_to_end(world):
    store, state, build = world
    async with build() as c:
        made = await c.post(f"{BASE}/replies", json={"review": "Great work on the sink! Call 408 555 0142.", "rating": 5, "reviewer_name": "Ana Ruiz"})
        assert made.status_code == 200
        body = made.json()
        assert body["outcome"] == "drafted" and body["reply"]["draft"] == SAFE_REPLY and body["reply"]["status"] == "open"
        item_id = body["reply"]["id"]
        listed = (await c.get(f"{BASE}/replies")).json()
        assert [r["id"] for r in listed] == [item_id] and listed[0]["draft"] == SAFE_REPLY
        refused = (await c.post(f"{BASE}/replies/{item_id}/approve", json={"text": "Thanks! A free estimate for you."})).json()
        assert refused["outcome"] == "refused" and refused["text"] is None and "offer:free_service" in refused["rules"]
        ok = (await c.post(f"{BASE}/replies/{item_id}/approve", json={"text": "Thank you, Ana, for the 5 stars!"})).json()
        assert ok == {"outcome": "approved", "language": "en", "text": "Thank you, Ana, for the 5 stars!", "rules": []}
        done = (await c.get(f"{BASE}/replies", params={"status": "done"})).json()
        assert len(done) == 1 and done[0]["draft"] is None
        again = await c.post(f"{BASE}/replies/{item_id}/approve", json={"text": "Thank you."})
        assert again.status_code == 409 and again.json()["code"] == "conflict" and set(again.json()["messages"]) == {"en", "es"}
        assert (await c.delete(f"{BASE}/replies/{item_id}")).status_code == 204
        assert (await c.get(f"{BASE}/replies")).json() == []
    assert state["slots"] == 1


async def test_a_refused_draft_is_a_200_with_rule_names_and_nothing_is_stored(world):
    store, _, build = world
    async with build(client=FakeNebiusClient(default=model_reply("It costs $90."))) as c:
        out = await c.post(f"{BASE}/replies", json={"review": "How much?"})
    assert out.status_code == 200 and out.json()["outcome"] == "refused" and out.json()["reply"] is None
    assert any(r.startswith("price:") for r in out.json()["rules"]) and "90" not in out.text
    assert store.items == {}


@pytest.mark.parametrize("body", [
    {}, {"review": ""}, {"review": "x" * 1501}, {"review": "ok", "rating": 6}, {"review": "ok", "rating": 0},
    {"review": "ok", "language": "fr"}, {"review": "ok", "extra": 1}, {"review": "ok", "own_text": "y" * 901},
    {"review": "ok", "reviewer_name": "n" * 81},
])
async def test_a_bad_body_is_a_422_that_does_not_echo_the_input(world, body):
    _, _, build = world
    async with build() as c:
        out = await c.post(f"{BASE}/replies", json=body)
    assert out.status_code == 422
    assert "xxxxxx" not in out.text and "yyyyyy" not in out.text


async def test_the_limit_is_a_429_with_retry_after_and_nothing_is_sent_to_the_model(world):
    _, state, build = world
    state["slot_error"] = RateLimitExceeded("public", 10, 120)
    client = FakeNebiusClient(default=model_reply())
    async with build(client=client) as c:
        out = await c.post(f"{BASE}/replies", json={"review": "Nice."})
    assert out.status_code == 429 and out.headers["retry-after"] == "120" and client.calls == []


async def test_the_open_cap_is_a_409_with_both_languages(world):
    _, _, build = world
    async with build(open_max=1) as c:
        assert (await c.post(f"{BASE}/replies", json={"review": "Nice."})).status_code == 200
        out = await c.post(f"{BASE}/replies", json={"review": "Nice again."})
    assert out.status_code == 409 and out.json()["code"] == "too_many_open" and set(out.json()["messages"]) == {"en", "es"}


async def test_a_store_failure_is_a_503_from_the_apps_own_route(world):
    store, _, build = world
    store.fail_on_create = True
    async with build() as c:
        out = await c.post(f"{BASE}/replies", json={"review": "Nice."})
    assert out.status_code == 503 and out.json()["code"] == "store_unavailable"


async def test_a_missing_or_foreign_item_is_the_bases_404(world):
    store, _, build = world
    foreign = await store.create(BUSINESS_ID, app="other-app", kind="review_reply", summary="x")
    async with build() as c:
        for item_id in (foreign.id, "00000000-0000-0000-0000-000000000000"):
            assert (await c.post(f"{BASE}/replies/{item_id}/approve", json={"text": "Thanks."})).status_code == 404
            assert (await c.delete(f"{BASE}/replies/{item_id}")).status_code == 404


async def test_the_model_failing_is_the_bases_502_and_nothing_is_stored(world):
    store, _, build = world
    async with build(client=FakeNebiusClient.api_error()) as c:
        out = await c.post(f"{BASE}/replies", json={"review": "Nice."})
    assert out.status_code == 502 and out.json()["code"] == "ai_unavailable" and store.items == {}


async def test_the_plugin_adds_no_exception_handler_and_the_health_route_needs_nothing():
    app = create_app(None, plugins=[ReviewbuPlugin()])  # type: ignore[arg-type]
    from agentbu.tools.handoff import HandoffStoreError, InvalidHandoffTransition

    assert HandoffStoreError not in app.exception_handlers and InvalidHandoffTransition not in app.exception_handlers
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.get("/api/reviewbu/health")).json() == {"app": "reviewbu", "ok": True}
