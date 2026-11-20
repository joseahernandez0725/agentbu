"""``POST /api/extension/captures`` (hybrid-capture task 7.1). Fakes only; real test Postgres.

The route takes a capture made with an ``extension`` token: the token decides the business and the channel
(``source_type = extension``), there is no owner override, and refused requests cost nothing.
"""
from __future__ import annotations

import httpx
import pytest
from capture_support import FakeComponents, bearer, issue_token, temp_business
from route_registry import ALL_LABELS, TOKEN_SCOPED
from sqlalchemy import select

from contentbu.api.app import create_app
from agentbu.auth.tokens import TokenRepository, build_token, parse_token
from contentbu.components import Classification
from contentbu.limits import ContentBuLimits
from agentbu.models import RateEvent
from contentbu.repository import ContentRepository

pytestmark = pytest.mark.integration

URL = "/api/extension/captures"
LINK = "https://www.irs.gov/businesses/small-businesses-self-employed"
BODY = {"content": "Quarterly estimated taxes are due on 15 Jan.", "source_url": LINK, "source_title": "IRS"}


def _client(session_factory, fakes, limits=None) -> httpx.AsyncClient:
    app = create_app(session_factory, component_factory=fakes.factory, limits=limits or ContentBuLimits())
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


async def _captures(session_factory, bid):
    async with session_factory() as s:
        return await ContentRepository(s).list_captures(bid)


async def test_an_extension_token_stores_a_verified_extension_capture_with_its_link(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        fakes = FakeComponents()
        token = await issue_token(session_factory, bid, "extension")
        async with _client(session_factory, fakes) as c:
            res = await c.post(URL, json=BODY, headers=bearer(token))
        assert res.status_code == 201, res.text
        assert res.json()["idea"]["title"]
        (capture,) = await _captures(session_factory, bid)
        assert capture.source_type == "extension"
        assert capture.source_url == LINK and capture.source_title == "IRS"
        assert capture.verified is True
        assert capture.content == BODY["content"]


async def test_the_channel_is_the_tokens_never_the_clients(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await issue_token(session_factory, bid, "extension")
        async with _client(session_factory, FakeComponents()) as c:
            res = await c.post(URL, json={**BODY, "source_type": "manual"}, headers=bearer(token))
        assert res.status_code == 422  # an unknown field is refused, never read
        assert await _captures(session_factory, bid) == []


@pytest.mark.parametrize("label", ["pwa", "mcp"])
async def test_other_labels_get_403_and_cost_nothing(session_factory, label):
    async with temp_business(session_factory) as (_, _, bid):
        fakes = FakeComponents()
        token = await issue_token(session_factory, bid, label)
        async with _client(session_factory, fakes) as c:
            res = await c.post(URL, json=BODY, headers=bearer(token))
        assert res.status_code == 403 and res.json()["code"] == "forbidden"
        assert fakes.nebius_calls == 0
        assert await _captures(session_factory, bid) == []


async def test_the_pwa_route_still_refuses_an_extension_token(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await issue_token(session_factory, bid, "extension")
        async with _client(session_factory, FakeComponents()) as c:
            res = await c.post(f"/api/businesses/{bid}/captures", json={"content": "x"}, headers=bearer(token))
        assert res.status_code == 403


async def test_missing_malformed_revoked_and_wrong_secret_tokens_get_401_and_zero_nebius_calls(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        fakes = FakeComponents()
        good = await issue_token(session_factory, bid, "extension")
        parsed = parse_token(good)
        async with session_factory() as s:
            repo = TokenRepository(s)
            revoked = await repo.issue(bid, "extension")
            await repo.revoke(revoked.token_id)
        wrong_secret = build_token(parsed.token_id, "0" * 64 if parsed.secret != "0" * 64 else "1" * 64)
        variants = {
            "missing": {},
            "empty": {"Authorization": "Bearer "},
            "wrong scheme": {"Authorization": f"Token {good}"},
            "junk": bearer("junk"),
            "revoked": bearer(revoked.token),
            "wrong secret": bearer(wrong_secret),
            "in the query string only": {},
        }
        async with _client(session_factory, fakes) as c:
            for name, headers in variants.items():
                url = f"{URL}?token={good}" if name == "in the query string only" else URL
                res = await c.post(url, json=BODY, headers=headers)
                assert res.status_code == 401, name
                assert res.json() == {"detail": "Missing or invalid access token.", "code": "unauthorized"}
                assert good not in res.text
            # 401 wins over a body that would be a 422.
            assert (await c.post(URL, json={"owner_override": True})).status_code == 401
        assert fakes.nebius_calls == 0
        assert await _captures(session_factory, bid) == []


async def test_owner_override_in_the_body_is_422_and_never_echoed(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        fakes = FakeComponents(classification=Classification.PERSONAL)
        token = await issue_token(session_factory, bid, "extension")
        secret = "MY-PRIVATE-TEXT-" + "z" * 40
        async with _client(session_factory, fakes) as c:
            res = await c.post(URL, json={"content": secret, "owner_override": True}, headers=bearer(token))
        assert res.status_code == 422
        assert secret not in res.text
        assert fakes.nebius_calls == 0  # refused before any Nebius work
        assert await _captures(session_factory, bid) == []


async def test_a_personal_text_is_discarded_and_stores_nothing(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        fakes = FakeComponents(classification=Classification.PERSONAL)
        token = await issue_token(session_factory, bid, "extension")
        secret = "my daughter's school recital on Friday"
        async with _client(session_factory, fakes) as c:
            res = await c.post(URL, json={"content": secret, "source_url": LINK}, headers=bearer(token))
        assert res.status_code == 200
        assert res.json() == {"discarded_count": 1, "override_available": False}  # no override on this channel
        assert secret not in res.text and LINK not in res.text
        assert await _captures(session_factory, bid) == []


async def test_the_rate_limit_is_the_capture_budget_of_the_token(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        fakes = FakeComponents()
        token = await issue_token(session_factory, bid, "extension")
        async with _client(session_factory, fakes, ContentBuLimits(captures_per_hour=2)) as c:
            for i in range(2):
                assert (await c.post(URL, json={"content": f"note {i}"}, headers=bearer(token))).status_code == 201
            calls = fakes.nebius_calls
            blocked = await c.post(URL, json={"content": "note 2"}, headers=bearer(token))
        assert blocked.status_code == 429 and blocked.json()["limit"] == "captures"
        assert fakes.nebius_calls == calls
        async with session_factory() as s:
            kinds = set((await s.execute(select(RateEvent.kind).where(RateEvent.token_id == parse_token(token).token_id))).scalars())
            assert kinds == {"capture"}
        assert len(await _captures(session_factory, bid)) == 2


async def test_the_token_decides_the_business(session_factory):
    async with temp_business(session_factory, "Ext Co A") as (_, _, a):
        async with temp_business(session_factory, "Ext Co B") as (_, _, b):
            token_b = await issue_token(session_factory, b, "extension")
            async with _client(session_factory, FakeComponents()) as c:
                assert (await c.post(URL, json=BODY, headers=bearer(token_b))).status_code == 201
            assert await _captures(session_factory, a) == []
            assert len(await _captures(session_factory, b)) == 1


async def test_bad_links_and_oversized_text_are_422_without_an_echo(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await issue_token(session_factory, bid, "extension")
        async with _client(session_factory, FakeComponents(), ContentBuLimits(max_content_chars=50)) as c:
            bad_link = await c.post(URL, json={"content": "hello", "source_url": "javascript:alert(1)"}, headers=bearer(token))
            too_long = await c.post(URL, json={"content": "x" * 51}, headers=bearer(token))
        assert bad_link.status_code == 422 and too_long.status_code == 422
        assert "javascript" not in bad_link.text
        assert await _captures(session_factory, bid) == []


# -- the route registry ---------------------------------------------------------------------


def test_every_token_scoped_route_of_the_app_is_in_the_registry():
    app = create_app(None, component_factory=FakeComponents().factory, limits=ContentBuLimits())  # type: ignore[arg-type]
    paths = app.openapi()["paths"]  # app.routes wraps included routers; the schema lists every served path
    served = {
        (method.upper(), path)
        for path, item in paths.items()
        # Routes outside ``/api/businesses/{id}``: the token alone decides the business (the open demo list is not one).
        # The health route (the shape every app has) needs no token and touches no business.
        if path.startswith("/api/")
        and not path.startswith("/api/businesses/")
        and path not in ("/api/demo-businesses", "/api/contentbu/health")
        for method in item
    }
    assert served == {(s.method, s.path) for s in TOKEN_SCOPED}


async def test_registry_routes_accept_only_their_labels(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        fakes = FakeComponents()
        tokens = {label: await issue_token(session_factory, bid, label) for label in ALL_LABELS}
        async with _client(session_factory, fakes) as c:
            for spec in TOKEN_SCOPED:
                assert (await c.request(spec.method, spec.url({}), **spec.request_kwargs())).status_code == 401
                for label, token in tokens.items():
                    res = await c.request(spec.method, spec.url({}), headers=bearer(token), **spec.request_kwargs())
                    if label in spec.labels:
                        assert res.status_code in (200, 201), (spec.name, res.text)
                    else:
                        assert res.status_code == 403, (spec.name, label)
