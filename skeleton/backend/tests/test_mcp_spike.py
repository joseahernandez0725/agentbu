"""MCP spike (capture spec, task 1.3): ``save_for_content`` behind ``/mcp/<token>``.

Fakes only: no live Nebius call. The token below is generated at run time, never a
literal. The spike auth is temporary and replaced by per-business tokens in task 6.
"""

from __future__ import annotations

import secrets
from contextlib import asynccontextmanager

import httpx
import httpx2
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import delete

from contentbu.api.app import SpikeMcpConfig, create_app
from contentbu.api.deps import Components
from contentbu.components import (
    Classification,
    FakeClassifier,
    FakeGenerator,
    FakeIdeaGenerator,
    FakeLLMReviewer,
)
from contentbu.components.nebius import NebiusAPIError
from contentbu.models import Business
from contentbu.repository import BusinessProfileInput, MemoryRepository

pytestmark = pytest.mark.integration

PERSONAL_TEXT = "my kid's birthday party plans"


@pytest.fixture
async def env(session_factory):
    async with session_factory() as session:
        repo = MemoryRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(name="Spike Co", topics=("tax",), audience=("smb",)),
        )
        bid = business.id
    yield bid, session_factory, "cbt_spike_" + secrets.token_hex(16)
    async with session_factory() as cleanup:
        await cleanup.execute(delete(Business).where(Business.id == bid))
        await cleanup.commit()


class Spy:
    """Records the fakes created per request so tests can count calls."""

    def __init__(self, classifier: FakeClassifier) -> None:
        self.classifier = classifier
        self.ideas = FakeIdeaGenerator()

    async def factory(self, repo, business_id, style_pack) -> Components:
        return Components(
            classifier=self.classifier,
            idea_generator=self.ideas,
            generator=FakeGenerator(),
            llm_reviewer=FakeLLMReviewer(),
        )


@asynccontextmanager
async def running(env, spy: Spy):
    bid, session_factory, token = env
    app = create_app(
        session_factory,
        component_factory=spy.factory,
        spike_mcp=SpikeMcpConfig(token=token, business_id=bid),
    )
    async with app.router.lifespan_context(app):
        yield app, bid, token


@asynccontextmanager
async def mcp_session(app, token: str):
    client = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
    )
    async with client:
        async with streamable_http_client(
            f"http://testserver/mcp/{token}", http_client=client
        ) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                yield session


async def test_lists_exactly_save_for_content(env):
    spy = Spy(FakeClassifier(default=Classification.BUSINESS_RELEVANT))
    async with running(env, spy) as (app, _, token):
        async with mcp_session(app, token) as session:
            tools = (await session.list_tools()).tools
    assert [t.name for t in tools] == ["save_for_content"]
    description = tools[0].description
    assert "ONLY" in description
    assert "look up and cite your sources" in description


async def test_valid_token_stores_capture_and_returns_idea_sentence(env):
    spy = Spy(FakeClassifier(default=Classification.BUSINESS_RELEVANT))
    async with running(env, spy) as (app, bid, token):
        async with mcp_session(app, token) as session:
            result = await session.call_tool(
                "save_for_content",
                {
                    "content": "Quarterly estimated taxes are due Jun 15.",
                    "sources": [{"url": "https://www.irs.gov/x", "title": "IRS"}],
                    "origin_app": "Claude",
                },
            )
        text = result.content[0].text
        assert not result.is_error
        assert text == "Saved. It became an idea: Canned idea."
        async with env[1]() as session_:
            captures = await MemoryRepository(session_).list_captures(bid)
    assert [c.content for c in captures] == ["Quarterly estimated taxes are due Jun 15."]
    stored = captures[0]
    assert (stored.source_type, stored.origin_app, stored.verified) == ("mcp", "Claude", True)
    assert stored.source_url == "https://www.irs.gov/x" and stored.source_title == "IRS"
    assert stored.sources == [{"url": "https://www.irs.gov/x", "title": "IRS"}]
    assert spy.classifier.contents == ["Quarterly estimated taxes are due Jun 15."]


async def test_save_without_sources_says_so_and_stores_an_unverified_capture(env):
    spy = Spy(FakeClassifier(default=Classification.BUSINESS_RELEVANT))
    async with running(env, spy) as (app, bid, token):
        async with mcp_session(app, token) as session:
            result = await session.call_tool(
                "save_for_content",
                {"content": "Quarterly taxes are due Jun 15.", "origin_app": "Claude"},
            )
        async with env[1]() as session_:
            (stored,) = await MemoryRepository(session_).list_captures(bid)
    assert not result.is_error
    assert result.content[0].text == (
        "Saved, but without sources: its figures can't be published until you add one."
    )
    assert (stored.source_type, stored.verified, stored.sources) == ("mcp", False, [])


async def test_bad_source_link_is_a_plain_tool_error_and_stores_nothing(env):
    spy = Spy(FakeClassifier(default=Classification.BUSINESS_RELEVANT))
    async with running(env, spy) as (app, bid, token):
        async with mcp_session(app, token) as session:
            result = await session.call_tool(
                "save_for_content",
                {"content": "tax stuff", "sources": [{"url": "javascript:alert(1)"}]},
            )
        async with env[1]() as session_:
            captures = await MemoryRepository(session_).list_captures(bid)
    assert result.is_error
    assert "http://" in result.content[0].text and "alert" not in result.content[0].text
    assert captures == [] and spy.classifier.contents == []


async def test_personal_capture_is_discarded_and_not_repeated(env):
    spy = Spy(FakeClassifier(default=Classification.PERSONAL))
    async with running(env, spy) as (app, bid, token):
        async with mcp_session(app, token) as session:
            result = await session.call_tool("save_for_content", {"content": PERSONAL_TEXT})
        async with env[1]() as session_:
            captures = await MemoryRepository(session_).list_captures(bid)
    text = result.content[0].text
    assert "not saved" in text and PERSONAL_TEXT not in text
    assert captures == []
    assert spy.ideas.call_count == 0


async def test_nebius_failure_is_a_plain_tool_error_and_stores_nothing(env):
    spy = Spy(FakeClassifier([NebiusAPIError("boom with secret detail")]))
    async with running(env, spy) as (app, bid, token):
        async with mcp_session(app, token) as session:
            result = await session.call_tool("save_for_content", {"content": "tax stuff"})
        async with env[1]() as session_:
            captures = await MemoryRepository(session_).list_captures(bid)
    assert result.is_error
    # The SDK prefixes tool errors ("Error executing tool ..."); the provider message never appears.
    assert result.content[0].text.endswith("The save did not complete. Try again.")
    assert "secret detail" not in result.content[0].text
    assert captures == []


@pytest.mark.parametrize(
    "suffix",
    ["/mcp", "/mcp/", "/mcp/wrong-token", "/mcp/{token}/extra", "/mcp/{token}/"],
)
async def test_bad_paths_are_refused_before_any_work(env, suffix):
    spy = Spy(FakeClassifier(default=Classification.BUSINESS_RELEVANT))
    async with running(env, spy) as (app, bid, token):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            res = await client.post(
                suffix.format(token=token),
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                headers={"Accept": "application/json, text/event-stream"},
            )
        async with env[1]() as session_:
            captures = await MemoryRepository(session_).list_captures(bid)
    assert res.status_code == 401
    assert res.json() == {"detail": "Missing or invalid access token."}
    assert token not in res.text
    assert captures == []
    assert spy.classifier.contents == []  # the classifier (Nebius) was never reached
    assert spy.ideas.call_count == 0


async def test_without_spike_config_there_is_no_mcp_endpoint(env):
    bid, session_factory, token = env
    app = create_app(session_factory)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        res = await client.post(f"/mcp/{token}", json={})
    assert res.status_code == 404
