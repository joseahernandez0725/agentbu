"""The public routes carry the base's gates (Requirement 11.1, 11.2, 14) and answer with allowlists only."""
from __future__ import annotations

import json
from uuid import uuid4

import pytest

from agentbu.components.fakes import FakeNebiusClient
from app_support import GOOD, PRIVATE, business, conversation_url, customer, http, info_url, make_app, model_turn

pytestmark = pytest.mark.integration


async def test_the_info_route_shows_only_public_facts_and_the_mode(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            r = await c.get(info_url(bid), headers=GOOD)
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "demo" and body["phone"] == "(555) 555-0101"
    assert body["services"] == ["Leak repairs under sinks", "Gutter cleaning"] and body["areas"] == ["Santa Clara", "Sunnyvale"]
    assert set(body) == {"name", "phone", "website", "email", "services", "hours", "areas", "mode", "languages",
                         "max_customer_turns", "max_turn_chars"}
    text = r.text
    assert all(v not in text for v in (PRIVATE["description"], PRIVATE["rule_data"]["license_number"], *PRIVATE["audience"]))
    assert r.headers["cache-control"] == "no-store" and "set-cookie" not in r.headers


@pytest.mark.parametrize("which", ["undeclared", "malformed", "unknown"])
async def test_an_undeclared_malformed_or_unknown_business_is_the_same_404(session_factory, which):
    async with business(session_factory) as bid:
        app = make_app(session_factory, [] if which == "undeclared" else [bid])
        target = {"undeclared": str(bid), "malformed": "not-a-uuid", "unknown": str(uuid4())}[which]
        async with http(app) as c:
            r = await c.get(f"/api/public/businesses/{target}/supportbu", headers=GOOD)
    assert r.status_code == 404 and r.json()["code"] == "not_found"


async def test_without_the_hash_key_the_routes_are_closed(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], public_ip_hash_key="")) as c:
            r = await c.get(info_url(bid), headers=GOOD)
    assert r.status_code == 503 and r.json()["code"] == "public_closed"


@pytest.mark.parametrize("headers", [{}, {"X-Firebase-AppCheck": "wrong"}])
async def test_a_bad_app_check_token_is_a_401(session_factory, headers):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            r = await c.post(conversation_url(bid), json={"choices": []}, headers=headers)
    assert r.status_code == 401


async def test_the_per_address_call_limit_answers_429_with_retry_after(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], public_per_ip_per_hour=2)) as c:
            codes = [(await c.get(info_url(bid), headers=GOOD)).status_code for _ in range(3)]
            last = await c.get(info_url(bid), headers=GOOD)
    assert codes == [200, 200, 429] and int(last.headers["retry-after"]) > 0


async def test_an_owner_authorization_header_changes_nothing(session_factory):
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            plain = await c.get(info_url(bid), headers=GOOD)
            with_auth = await c.get(info_url(bid), headers={**GOOD, "Authorization": "Bearer cbt_" + "0" * 32 + "_" + "0" * 64})
    assert plain.json() == with_auth.json()


async def test_an_oversized_body_is_refused_before_the_route_runs(session_factory):
    client = FakeNebiusClient(default=model_turn())
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=client)) as c:
            big = json.dumps({"turns": customer("x" * 400) * 60})  # well over 16 KiB
            r = await c.post(conversation_url(bid), content=big, headers={**GOOD, "Content-Type": "application/json"})
    assert r.status_code == 413 and client.calls == []


async def test_a_bad_body_is_a_422_that_echoes_nothing(session_factory):
    secret = "my-secret-phone-5550001111-zq"
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid])) as c:
            r = await c.post(conversation_url(bid), json={"turns": [{"role": "system", "text": secret}]}, headers=GOOD)
    assert r.status_code == 422 and secret not in r.text
