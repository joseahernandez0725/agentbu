"""The MCP connector (capture spec task 6): gateway authentication and ``save_for_content``.

The in-process SDK client talks to the real ASGI app. Fakes only: no live Nebius call.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from uuid import uuid4

import httpx
import httpx2
import pytest
from capture_support import FakeComponents, issue_token, temp_business
from hypothesis import given, settings
from hypothesis import strategies as st
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import func, select

from contentbu.api.app import create_app
from agentbu.auth.tokens import TokenRepository, build_token, parse_token
from contentbu.components import Classification, FakeClassifier, FakeIdeaGenerator
from agentbu.components.nebius import NebiusAPIError
from contentbu.limits import ContentBuLimits
from contentbu.mcp_server.server import (
    IDEA_PENDING_RESULT,
    NO_SOURCES_RESULT,
    NOT_COMPLETED_RESULT,
    PERSONAL_RESULT,
)
from agentbu.models import RateEvent
from contentbu.repository import ContentRepository

pytestmark = pytest.mark.integration

PERSONAL_TEXT = "my kid's birthday party plans"
HOSTS = ("testserver",)


class Rig:
    def __init__(self, session_factory, bid, fakes, limits) -> None:
        self.session_factory, self.bid, self.fakes = session_factory, bid, fakes
        self.app = create_app(session_factory, component_factory=fakes.factory, limits=limits)
        self.tokens: dict[str, str] = {}

    async def captures(self):
        async with self.session_factory() as s:
            return await ContentRepository(s).list_captures(self.bid)

    async def rate_events(self) -> int:
        async with self.session_factory() as s:
            return await s.scalar(select(func.count()).select_from(RateEvent))


@asynccontextmanager
async def rig(session_factory, *, classification=Classification.BUSINESS_RELEVANT, fakes=None, **limits):
    async with temp_business(session_factory) as (_, _, bid):
        fakes = fakes or FakeComponents(classification=classification)
        r = Rig(session_factory, bid, fakes, ContentBuLimits(mcp_allowed_hosts=HOSTS, **limits))
        r.tokens = {label: await issue_token(session_factory, bid, label) for label in ("mcp", "extension", "pwa")}
        async with r.app.router.lifespan_context(r.app):
            yield r


@asynccontextmanager
async def mcp_session(r: Rig, token: str, *, via: str = "path"):
    headers = {"Authorization": f"Bearer {token}"} if via == "bearer" else {}
    url = f"http://testserver/mcp/{token}" if via == "path" else "http://testserver/mcp"
    client = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=r.app), base_url="http://testserver", headers=headers
    )
    async with client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                yield session


async def call(r: Rig, args: dict, *, via: str = "path", token: str | None = None):
    async with mcp_session(r, token or r.tokens["mcp"], via=via) as session:
        return await session.call_tool("save_for_content", args)


# -- the tool ---------------------------------------------------------------------------------


async def test_lists_exactly_save_for_content_with_no_business_or_override_parameter(session_factory):
    async with rig(session_factory) as r:
        async with mcp_session(r, r.tokens["mcp"]) as session:
            tools = (await session.list_tools()).tools
    assert [t.name for t in tools] == ["save_for_content"]
    description = tools[0].description
    assert "ONLY when the owner explicitly asks" in description
    assert "look up and cite your sources" in description
    assert set(tools[0].input_schema["properties"]) == {"content", "sources", "origin_app"}
    assert tools[0].input_schema["required"] == ["content"]


@pytest.mark.parametrize("via", ["path", "bearer"])
async def test_a_valid_mcp_token_stores_one_capture_with_the_origin_and_all_sources(session_factory, via):
    async with rig(session_factory) as r:
        result = await call(
            r,
            {
                "content": "Quarterly estimated taxes are due Jun 15.",
                "origin_app": "Claude",
                "sources": [
                    {"url": "https://www.irs.gov/a", "title": "IRS A"},
                    {"url": "https://www.irs.gov/b"},
                ],
            },
            via=via,
        )
        (stored,) = await r.captures()
        assert not result.is_error
        assert result.content[0].text == "Saved. It became an idea: Canned idea."
        assert (stored.source_type, stored.origin_app, stored.verified) == ("mcp", "Claude", True)
        assert (stored.source_url, stored.source_title) == ("https://www.irs.gov/a", "IRS A")
        assert stored.sources == [
            {"url": "https://www.irs.gov/a", "title": "IRS A"},
            {"url": "https://www.irs.gov/b", "title": ""},
        ]
        assert (datetime_now() - stored.captured_at).total_seconds() < 60
        assert r.fakes.classifier.contents == ["Quarterly estimated taxes are due Jun 15."]
        # The classifier saw the content only: no link, no title.
        assert "irs.gov" not in " ".join(r.fakes.classifier.contents)


def datetime_now():
    import datetime as dt

    return dt.datetime.now(dt.UTC)


async def test_a_save_without_sources_says_so_and_is_unverified(session_factory):
    async with rig(session_factory) as r:
        result = await call(r, {"content": "Taxes are due Jun 15.", "origin_app": "Claude"})
        (stored,) = await r.captures()
    assert result.content[0].text == NO_SOURCES_RESULT == (
        "Saved, but without sources: its figures can't be published until you add one."
    )
    assert (stored.source_type, stored.verified, stored.sources) == ("mcp", False, [])


async def test_a_personal_capture_is_discarded_and_never_repeated_and_no_override_exists(session_factory):
    async with rig(session_factory, classification=Classification.PERSONAL) as r:
        plain = await call(r, {"content": PERSONAL_TEXT})
        # Smuggled parameters change nothing: there is no override on this channel.
        sneaky = await call(r, {"content": PERSONAL_TEXT, "owner_override": True, "business_id": str(uuid4())})
        async with r.session_factory() as s:
            counter = await ContentRepository(s).get_discarded_count(r.bid)
        assert [c.content for c in await r.captures()] == []
    for result in (plain, sneaky):
        assert result.content[0].text == PERSONAL_RESULT and PERSONAL_TEXT not in result.content[0].text
    assert counter == 2 and r.fakes.ideas.call_count == 0
    assert r.fakes.classifier.call_count == 2  # the classifier ran both times: no override


async def test_nebius_failure_before_the_write_is_a_plain_error_and_stores_nothing(session_factory):
    fakes = FakeComponents()
    fakes.classifier = FakeClassifier([NebiusAPIError("boom with secret detail")])
    async with rig(session_factory, fakes=fakes) as r:
        result = await call(r, {"content": "tax stuff", "sources": [{"url": "https://a.com/x"}]})
        assert await r.captures() == []
    assert result.is_error and result.content[0].text.endswith(NOT_COMPLETED_RESULT)
    assert "secret detail" not in result.content[0].text


async def test_a_failure_in_the_idea_step_keeps_the_capture_and_says_so(session_factory):
    fakes = FakeComponents()
    fakes.ideas = FakeIdeaGenerator([NebiusAPIError("idea failed")])
    async with rig(session_factory, fakes=fakes) as r:
        result = await call(r, {"content": "tax stuff", "sources": [{"url": "https://a.com/x"}]})
        stored = await r.captures()
        async with r.session_factory() as s:
            ideas = await ContentRepository(s).list_ideas(r.bid)
    assert not result.is_error and result.content[0].text == IDEA_PENDING_RESULT
    assert len(stored) == 1 and ideas == []


# -- caps and the rate limit -------------------------------------------------------------------


async def test_caps_return_tool_errors_naming_the_cap_and_cost_nothing(session_factory):
    async with rig(session_factory, max_content_chars=50, max_sources=2) as r:
        too_long = await call(r, {"content": "x" * 51})
        too_many = await call(
            r, {"content": "ok", "sources": [{"url": f"https://a.com/{i}"} for i in range(3)]}
        )
        bad_link = await call(r, {"content": "ok", "sources": [{"url": "javascript:alert('XSECRETX')"}]})
        empty = await call(r, {"content": "   "})
        assert await r.captures() == [] and await r.rate_events() == 0
        assert r.fakes.nebius_calls == 0
    texts = [x.content[0].text for x in (too_long, too_many, bad_link, empty)]
    assert all(x.is_error for x in (too_long, too_many, bad_link, empty))
    assert "50 characters" in texts[0] and "limit is 2" in texts[1] and "http://" in texts[2]
    assert "XSECRETX" not in texts[2]


async def test_the_hourly_limit_is_a_tool_error_with_the_same_message_as_rest(session_factory):
    async with rig(session_factory, captures_per_hour=2) as r:
        for i in range(2):
            ok = await call(r, {"content": f"note {i}", "sources": [{"url": "https://a.com/x"}]})
            assert not ok.is_error
        calls = r.fakes.nebius_calls
        blocked = await call(r, {"content": "note 2", "sources": [{"url": "https://a.com/x"}]})
        assert r.fakes.nebius_calls == calls and len(await r.captures()) == 2
        # The REST route says the same thing for the same token budget.
        async with r.session_factory() as s:
            from agentbu.auth.ratelimit import RateLimiter
            from agentbu.auth.errors import RateLimitExceeded

            with pytest.raises(RateLimitExceeded) as exc:
                await RateLimiter(s, r.app.state.limits).check(parse_token(r.tokens["mcp"]).token_id, "capture")
    assert blocked.is_error
    assert blocked.content[0].text.endswith(exc.value.message)
    assert "captures" in exc.value.message and "2 per hour" in exc.value.message


async def test_a_discarded_capture_consumes_a_slot_over_mcp(session_factory):
    async with rig(session_factory, classification=Classification.PERSONAL, captures_per_hour=1) as r:
        await call(r, {"content": PERSONAL_TEXT})
        blocked = await call(r, {"content": PERSONAL_TEXT})
        assert blocked.is_error and r.fakes.classifier.call_count == 1


# -- the gateway --------------------------------------------------------------------------------


async def _post(r: Rig, path: str, headers: dict | None = None):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=r.app), base_url="http://testserver") as client:
        return await client.post(
            path,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream", **(headers or {})},
        )


async def test_refused_requests_make_zero_nebius_calls_and_store_nothing(session_factory):
    async with rig(session_factory) as r:
        mcp, ext, pwa = r.tokens["mcp"], r.tokens["extension"], r.tokens["pwa"]
        async with r.session_factory() as s:
            revoked = await TokenRepository(s).issue(r.bid, "mcp")
            await TokenRepository(s).revoke(revoked.token_id)
        other = build_token(uuid4(), parse_token(mcp).secret)
        cases = [
            ("no token", "/mcp", None, 401),
            ("empty path", "/mcp/", None, 401),
            ("junk path", "/mcp/not-a-token", None, 401),
            ("junk bearer", "/mcp", {"Authorization": "Bearer nope"}, 401),
            ("unknown id", f"/mcp/{other}", None, 401),
            ("revoked path", f"/mcp/{revoked.token}", None, 401),
            ("revoked bearer", "/mcp", {"Authorization": f"Bearer {revoked.token}"}, 401),
            ("extra segment", f"/mcp/{mcp}/extra", None, 401),
            ("trailing slash", f"/mcp/{mcp}/", None, 401),
            ("mismatch", f"/mcp/{mcp}", {"Authorization": f"Bearer {revoked.token}"}, 401),
            ("mismatch reversed", f"/mcp/{revoked.token}", {"Authorization": f"Bearer {mcp}"}, 401),
            ("extension label path", f"/mcp/{ext}", None, 403),
            ("pwa label path", f"/mcp/{pwa}", None, 403),
            ("pwa label bearer", "/mcp", {"Authorization": f"Bearer {pwa}"}, 403),
        ]
        for name, path, headers, expected in cases:
            res = await _post(r, path, headers)
            assert res.status_code == expected, name
            for value in (mcp, ext, pwa, revoked.token):
                assert value not in res.text and value not in str(res.headers)
        assert r.fakes.nebius_calls == 0 and await r.captures() == [] and await r.rate_events() == 0
        # The same token in a matching header and path is fine.
        ok = await _post(r, f"/mcp/{mcp}", {"Authorization": f"Bearer {mcp}"})
        assert ok.status_code == 200


async def test_the_token_is_stripped_before_the_sdk_and_the_query_string_is_ignored(session_factory):
    async with rig(session_factory) as r:
        res = await _post(r, f"/mcp/{r.tokens['mcp']}?token=ignored&x=1")
        assert res.status_code == 200 and r.tokens["mcp"] not in res.text


async def test_rest_routes_do_not_accept_an_mcp_token(session_factory):
    async with rig(session_factory) as r:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=r.app), base_url="http://testserver") as client:
            res = await client.post(
                f"/api/businesses/{r.bid}/captures", json={"content": "x"},
                headers={"Authorization": f"Bearer {r.tokens['mcp']}"},
            )
    assert res.status_code == 403


async def test_the_host_check_follows_mcp_allowed_hosts(session_factory):
    async with temp_business(session_factory) as (_, _, bid):
        token = await issue_token(session_factory, bid, "mcp")
        for hosts, expected in [((), 421), (("example.org",), 421), (("testserver",), 200), (("*",), 200)]:
            app = create_app(session_factory, component_factory=FakeComponents().factory, limits=ContentBuLimits(mcp_allowed_hosts=hosts))
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                    res = await client.post(
                        f"/mcp/{token}", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                        headers={"Accept": "application/json, text/event-stream"},
                    )
            assert res.status_code == expected, hosts


# Feature: capture, Property C2: Authentication gate (the MCP entry point)
# Validates: Requirements 5.9, 7.5, 7.9, 10.2
_variants = st.sampled_from(
    ["none", "junk", "truncated", "flipped", "unknown", "revoked", "ext", "pwa", "mismatch"]
)


@settings(max_examples=60, deadline=None)
@given(variant=_variants, via=st.sampled_from(["path", "bearer"]), n=st.integers(0, 10_000))
async def test_c2_mcp_refusals_change_nothing_and_cost_nothing(session_factory, variant, via, n):
    async with rig(session_factory) as r:
        async with r.session_factory() as s:
            revoked = await TokenRepository(s).issue(r.bid, "mcp")
            await TokenRepository(s).revoke(revoked.token_id)
        good = r.tokens["mcp"]
        parsed = parse_token(good)
        token = {
            "none": None,
            "junk": f"junk-{n}",
            "truncated": good[: 1 + n % (len(good) - 1)],
            "flipped": good[:-1] + ("0" if good[-1] != "0" else "1"),
            "unknown": build_token(uuid4(), parsed.secret),
            "revoked": revoked.token,
            "ext": r.tokens["extension"],
            "pwa": r.tokens["pwa"],
            "mismatch": good,
        }[variant]
        headers = {}
        if token is None:
            path = "/mcp"
        elif variant == "mismatch":
            path, headers = f"/mcp/{good}", {"Authorization": f"Bearer {revoked.token}"}
        elif via == "path":
            path = f"/mcp/{token}"
        else:
            path, headers = "/mcp", {"Authorization": f"Bearer {token}"}
        res = await _post(r, path, headers)
        assert res.status_code == (403 if variant in ("ext", "pwa") else 401)
        assert r.fakes.nebius_calls == 0 and await r.captures() == [] and await r.rate_events() == 0
