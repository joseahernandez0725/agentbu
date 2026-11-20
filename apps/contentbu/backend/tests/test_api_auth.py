"""Authentication of the API (capture spec tasks 3.3 to 3.6): examples and property C2.

Fakes only; real test Postgres. The fake Nebius components are shared by the whole app so
a test can assert that a refused request made zero Nebius calls.
"""

from __future__ import annotations

import uuid
from uuid import uuid4

import httpx
import pytest
from api_env import Env
from capture_support import FakeComponents, bearer, issue_token
from hypothesis import given, settings
from hypothesis import strategies as st
from route_registry import ALL_LABELS, OPEN_GETS, OPEN_PHOTO_GETS, PROTECTED, RouteSpec
from sqlalchemy import delete, func, select

from contentbu.api.app import create_app
from agentbu.auth.tokens import TokenRepository, build_token, parse_token
from contentbu.limits import ContentBuLimits
from agentbu.models import (
    Business,
    BusinessProfile,
    Capture,
    RateEvent,
)
from contentbu.models import (
    Claim,
    ContentPost,
    Idea,
    OwnerEdit,
)
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import (
    ClaimInput,
    IdeaInput,
    ContentRepository,
    PostInput,
)

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
async def env(session_factory):
    e = Env(session_factory)
    await e.setup()
    yield e
    await e.teardown()


def _request(client: httpx.AsyncClient, spec: RouteSpec, ids: dict, headers: dict | None = None):
    return client.request(spec.method, spec.url(ids), headers=headers, **spec.request_kwargs())


# -- property C2 -----------------------------------------------------------------------


def _flip(token: str, index: int) -> str:
    pos = 4 + index % (len(token) - 4)
    ch = token[pos]
    if ch == "_":  # keep the format: flip a hex digit instead
        pos += 1
        ch = token[pos]
    replacement = "0" if ch != "0" else "1"
    return token[:pos] + replacement + token[pos + 1:]


@st.composite
def _variant(draw):
    """(name, expected status). The token is derived from the env inside the test."""
    kind = draw(
        st.sampled_from(
            [
                "missing", "empty_bearer", "wrong_scheme", "junk", "truncated", "flipped",
                "swapped", "unknown_id", "revoked", "other_business", "wrong_label_mcp",
                "wrong_label_extension", "unknown_business_no_token",
            ]
        )
    )
    return kind, draw(st.integers(0, 10_000)), draw(st.integers(1, 200))


EXPECTED = {
    "other_business": 404,
    "wrong_label_mcp": 403,
    "wrong_label_extension": 403,
}


def _headers_for(env: Env, kind: str, n: int, cut: int) -> dict | None:
    good = env.tokens["pwa"]
    parsed = parse_token(good)
    if kind in ("missing", "unknown_business_no_token"):
        return {}
    if kind == "empty_bearer":
        return {"Authorization": "Bearer "}
    if kind == "wrong_scheme":
        return {"Authorization": f"Token {good}"}
    if kind == "junk":
        return bearer(f"junk-{n}")
    if kind == "truncated":
        return bearer(good[: max(0, min(len(good) - 1, cut))])
    if kind == "flipped":
        return bearer(_flip(good, n))
    if kind == "swapped":
        return bearer(f"cbt_{parsed.secret[:32]}_{parsed.token_id.hex}{parsed.secret[32:]}")
    if kind == "unknown_id":
        return bearer(build_token(uuid4(), parsed.secret))
    if kind == "revoked":
        return bearer(env.revoked)
    if kind == "other_business":
        return bearer(env.b_pwa)
    if kind == "wrong_label_mcp":
        return bearer(env.tokens["mcp"])
    if kind == "wrong_label_extension":
        return bearer(env.tokens["extension"])
    raise AssertionError(kind)


# Feature: capture, Property C2: Authentication gate
# Validates: Requirements 7.5, 7.6, 7.7, 7.8, 7.9, 10.2
@settings(max_examples=150, deadline=None)
@given(route=st.sampled_from(PROTECTED), variant=_variant())
async def test_c2_refused_requests_change_nothing_and_cost_nothing(env, route, variant):
    kind, n, cut = variant
    ids = dict(env.ids)
    if kind == "unknown_business_no_token":
        ids["bid"] = uuid4()
    before, calls_before = await env.snapshot(), env.fakes.nebius_calls
    async with env.client() as client:
        res = await _request(client, route, ids, _headers_for(env, kind, n, cut))
    expected = EXPECTED.get(kind, 401)
    assert res.status_code == expected, (kind, res.text)
    assert await env.snapshot() == before  # nothing stored or changed
    assert env.fakes.nebius_calls == calls_before  # zero Nebius calls
    body = res.text
    for secret in (*env.tokens.values(), env.b_pwa, env.revoked):
        assert secret not in body
    if expected == 401:
        assert res.json() == {"detail": "Missing or invalid access token.", "code": "unauthorized"}
        assert res.headers["www-authenticate"] == "Bearer"
    if expected == 404:
        assert res.json() == {"detail": "Not found", "code": "not_found"}


@settings(max_examples=40, deadline=None)
@given(path=st.sampled_from(OPEN_GETS))
async def test_c2_read_routes_need_no_token(env, path):
    async with env.client() as client:
        res = await client.get(path.format(**{k: str(v) for k, v in env.ids.items()}))
    assert res.status_code == 200
    # ...and expose no token or hash.
    text = res.text
    assert not any(t in text for t in env.tokens.values())
    assert "token_hash" not in text and "cbt_" not in text


async def test_the_photo_read_route_is_open(env):
    # The registry's capture is a text capture: an open read answers 404 (no photo), never 401.
    async with env.client() as client:
        for path in OPEN_PHOTO_GETS:
            res = await client.get(path.format(**{k: str(v) for k, v in env.ids.items()}))
            assert res.status_code == 404 and res.json()["code"] == "not_found"


async def test_unknown_business_with_no_token_answers_401_not_404(env):
    async with env.client() as client:
        res = await client.post(f"/api/businesses/{uuid4()}/captures", json={"content": "x"})
        assert res.status_code == 401
        malformed = await client.post("/api/businesses/not-a-uuid/captures", json={"content": "x"})
        assert malformed.status_code == 401  # auth wins over path validation too
        invalid_body = await client.post(f"/api/businesses/{env.a}/captures", json={})
        assert invalid_body.status_code == 401  # ...and over body validation


# -- examples: allowed use ----------------------------------------------------------------


async def test_the_pwa_token_is_accepted_on_every_protected_route(env, session_factory):
    # Fresh business so the writes do not disturb the shared one.
    e = Env(session_factory)
    await e.setup()
    try:
        async with e.client() as client:
            for spec in PROTECTED:
                if spec.name == "generate":
                    continue  # needs a generator script; covered in test_rate_limit
                headers = bearer(e.tokens["pwa"])
                res = await _request(client, spec, e.ids, headers)
                if spec.name == "submit photo":
                    # Accepted, then refused by the professional-services pack (no photo input).
                    assert res.status_code == 422 and res.json()["code"] == "photo_not_accepted", res.text
                    continue
                if spec.name == "attach research":
                    # Accepted, then a plain 404 from the service: the registry's capture id does not exist.
                    assert res.status_code == 404 and res.json()["code"] == "not_found", res.text
                    continue
                assert res.status_code not in (401, 403, 404, 422), (spec.name, res.status_code, res.text)
    finally:
        await e.teardown()


async def test_a_pwa_token_of_another_business_gets_404_and_other_labels_403(env):
    async with env.client() as client:
        for spec in PROTECTED:
            other = await _request(client, spec, env.ids, bearer(env.b_pwa))
            assert other.status_code == 404
            for label in ("mcp", "extension"):
                res = await _request(client, spec, env.ids, bearer(env.tokens[label]))
                assert res.status_code == 403, (spec.name, label)
                assert res.json() == {"detail": "This access token cannot be used here.", "code": "forbidden"}


async def test_authorization_scheme_is_case_insensitive(env, session_factory):
    e = Env(session_factory)
    await e.setup()
    try:
        async with e.client() as client:
            res = await client.put(
                f"/api/businesses/{e.a}/profile", json={"name": "Auth Co A2"},
                headers={"Authorization": f"bearer {e.tokens['pwa']}"},
            )
        assert res.status_code == 200
    finally:
        await e.teardown()


async def test_a_token_in_the_query_string_is_ignored(env):
    async with env.client() as client:
        res = await client.put(
            f"/api/businesses/{env.a}/profile?token={env.tokens['pwa']}", json={"name": "Nope"}
        )
    assert res.status_code == 401


async def test_last_used_is_recorded_on_use(env, session_factory):
    async with session_factory() as s:
        before = {t.token_id: t.last_used_at for t in await TokenRepository(s).list_for_business(env.a)}
    async with env.client() as client:
        await client.post(f"/api/businesses/{env.a}/ideas/{env.ids['iid']}/reject", headers=bearer(env.tokens["pwa"]))
    async with session_factory() as s:
        rows = {t.token_id: t for t in await TokenRepository(s).list_for_business(env.a)}
    used = parse_token(env.tokens["pwa"]).token_id
    assert rows[used].last_used_at is not None
    assert before[used] is None or rows[used].last_used_at >= before[used]


# -- 422 bodies never echo input; the PWA is always the manual channel ---------------------------


async def test_validation_errors_do_not_echo_the_submitted_value(env):
    secret = "SECRET-CAPTURE-TEXT-" + "x" * 50
    async with env.client(headers=bearer(env.tokens["pwa"])) as client:
        bad_type = await client.post(f"/api/businesses/{env.a}/captures", json={"content": secret, "owner_override": secret})
        too_many = await client.post(
            f"/api/businesses/{env.a}/captures",
            json={"content": secret, "sources": [{"url": "https://a.com/%d" % i} for i in range(101)]},
        )
        empty = await client.post(f"/api/businesses/{env.a}/captures", json={"content": ""})
    for res in (bad_type, too_many, empty):
        assert res.status_code == 422
        assert "SECRET-CAPTURE-TEXT" not in res.text
        assert all(set(e) == {"loc", "msg"} for e in res.json()["detail"])


async def test_unsafe_links_and_oversized_content_are_refused_without_echo(env, session_factory):
    e = Env(session_factory)
    e.app = create_app(session_factory, component_factory=e.fakes.factory, limits=ContentBuLimits(max_content_chars=50, max_sources=2))
    await e.setup()
    try:
        async with e.client(headers=bearer(e.tokens["pwa"])) as client:
            url = f"/api/businesses/{e.a}/captures"
            js = await client.post(url, json={"content": "ok", "sources": [{"url": "javascript:alert('SECRETX')"}]})
            big = await client.post(url, json={"content": "BIGSECRET" + "y" * 60})
            many = await client.post(url, json={"content": "ok", "sources": [{"url": f"https://a.com/{i}"} for i in range(3)]})
        for res in (js, big, many):
            assert res.status_code == 422
            assert "SECRETX" not in res.text and "BIGSECRET" not in res.text
        assert "http" in js.json()["detail"] and "50" in big.json()["detail"] and "2" in many.json()["detail"]
        assert e.fakes.nebius_calls == 0  # refused before any Nebius call
        assert (await e.snapshot())["captures"] == 1  # only the one from setup
    finally:
        await e.teardown()


async def test_the_pwa_route_is_the_manual_channel_whatever_the_body_says(env, session_factory):
    e = Env(session_factory)
    await e.setup()
    try:
        async with e.client(headers=bearer(e.tokens["pwa"])) as client:
            res = await client.post(
                f"/api/businesses/{e.a}/captures",
                json={"content": "my note", "source_type": "mcp", "origin_app": "ChatGPT",
                      "sources": [{"url": "https://www.irs.gov/p", "title": "IRS"}]},
            )
        assert res.status_code == 201
        cap = res.json()["idea"]["captures"][0]
        assert (cap["source_type"], cap["origin_app"], cap["verified"]) == ("manual", "", True)
        assert cap["source_url"] == "https://www.irs.gov/p" and cap["sources"][0]["title"] == "IRS"
    finally:
        await e.teardown()


async def test_owner_override_still_works_through_the_pwa(session_factory):
    from contentbu.components import Classification

    e = Env(session_factory)
    e.fakes = FakeComponents(classification=Classification.PERSONAL)
    e.app = create_app(session_factory, component_factory=e.fakes.factory)
    await e.setup()
    try:
        async with e.client(headers=bearer(e.tokens["pwa"])) as client:
            url = f"/api/businesses/{e.a}/captures"
            discarded = await client.post(url, json={"content": "my kid's party"})
            assert discarded.json() == {"discarded_count": 1, "override_available": True}
            kept = await client.post(url, json={"content": "my kid's party", "owner_override": True})
            assert kept.status_code == 201
    finally:
        await e.teardown()


# -- CORS -----------------------------------------------------------------------------------


async def test_cors_preflight_for_an_allowed_and_a_disallowed_origin(session_factory):
    ext = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
    app = create_app(session_factory, limits=ContentBuLimits(cors_allowed_origins=(ext,)))
    headers = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"}
    path = f"/api/businesses/{uuid4()}/captures"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        ok = await client.options(path, headers={**headers, "Origin": ext})
        assert ok.status_code == 200
        assert ok.headers["access-control-allow-origin"] == ext
        assert "authorization" in ok.headers["access-control-allow-headers"].lower()
        assert "access-control-allow-credentials" not in ok.headers
        assert "DELETE" not in ok.headers["access-control-allow-methods"]
        bad = await client.options(path, headers={**headers, "Origin": "https://evil.example"})
        assert bad.status_code == 400 and "access-control-allow-origin" not in bad.headers
        # An actual request from an allowed origin carries the header; from another it does not.
        res = await client.get(f"/api/businesses/{uuid4()}", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in res.headers


async def test_empty_cors_setting_allows_no_cross_origin_access(session_factory):
    app = create_app(session_factory)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        res = await client.options(
            f"/api/businesses/{uuid4()}/captures",
            headers={"Origin": "https://a.example", "Access-Control-Request-Method": "POST"},
        )
        assert "access-control-allow-origin" not in res.headers
