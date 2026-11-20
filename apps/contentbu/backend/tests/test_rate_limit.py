"""Rate limiting per token (capture spec task 4) and property C3. Fakes only."""

from __future__ import annotations

import asyncio
import datetime as dt
from uuid import uuid4

import httpx
import pytest
from capture_support import FakeComponents, bearer, issue_token, temp_business
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import func, select

from contentbu.api.app import create_app
from agentbu.auth.errors import RateLimitExceeded
from agentbu.auth.ratelimit import WINDOW, RateLimiter
from agentbu.auth.tokens import TokenRepository
from contentbu.components import FakeGenerator, FakeIdeaGenerator, FakeLLMReviewer
from contentbu.components.protocols import Classification
from contentbu.limits import ContentBuLimits
from agentbu.models import RateEvent
from agentbu.origin import CaptureOrigin
from agentbu.repository import CaptureInput
from contentbu.repository import IdeaInput
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import CaptureDeps, GenerationDeps, generate_content, submit_capture
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

T0 = dt.datetime(2026, 11, 8, 12, 0, tzinfo=dt.UTC)
HOUR = 3600


# -- C3: the sliding window -------------------------------------------------------------


@st.composite
def _calls(draw):
    limit = draw(st.integers(1, 40))
    steps = draw(
        st.lists(
            st.tuples(
                st.integers(0, 2400),  # seconds since the previous call (bursts and 40 min gaps)
                st.sampled_from(["capture", "generation"]),
            ),
            min_size=1,
            max_size=60,
        )
    )
    return limit, steps


# Feature: capture, Property C3: Rate limit window
# Validates: Requirements 9.1, 9.4, 9.5, 9.7, 10.2
@settings(max_examples=100, deadline=None)
@given(scenario=_calls())
async def test_c3_the_window_never_lets_more_than_the_limit_through(session_factory, scenario):
    limit, steps = scenario
    async with temp_business(session_factory) as (_, session, bid):
        token = await TokenRepository(session).issue(bid, "pwa")
        limiter = RateLimiter(session, ContentBuLimits(captures_per_hour=limit, generations_per_hour=limit))

        accepted: dict[str, list[dt.datetime]] = {"capture": [], "generation": []}
        now = T0
        for gap, kind in steps:
            now += dt.timedelta(seconds=gap)
            in_window = [t for t in accepted[kind] if t > now - WINDOW]
            # Rows inside the window (pruning only removes rows older than two hours).
            recent = select(func.count()).select_from(RateEvent).where(RateEvent.created_at > now - WINDOW)
            before = await session.scalar(recent)
            try:
                await limiter.check(token.token_id, kind, now)
                took_slot = True
            except RateLimitExceeded as exc:
                took_slot = False
                assert exc.kind == kind and 1 <= exc.retry_after_s <= HOUR
                # Retrying that many seconds later would be accepted (the oldest slot expired).
                later = now + dt.timedelta(seconds=exc.retry_after_s)
                assert len([t for t in accepted[kind] if t > later - WINDOW]) < limit
            after = await session.scalar(recent)

            # Accepted exactly when the window has room; a rejected call inserts nothing.
            assert took_slot == (len(in_window) < limit)
            assert after - before == (1 if took_slot else 0)
            if took_slot:
                accepted[kind].append(now)

        # In any sliding hour at most ``limit`` accepted calls, per kind (kinds independent).
        for times in accepted.values():
            for t in times:
                assert len([u for u in times if t - WINDOW < u <= t]) <= limit


async def test_c3_many_simultaneous_calls_never_exceed_the_limit(session_factory):
    async with temp_business(session_factory) as (_, session, bid):
        token = await TokenRepository(session).issue(bid, "pwa")
        limits = ContentBuLimits(captures_per_hour=7)

        async def one() -> bool:
            async with session_factory() as s:
                try:
                    await RateLimiter(s, limits).check(token.token_id, "capture")
                    return True
                except RateLimitExceeded:
                    return False

        results = await asyncio.gather(*(one() for _ in range(30)))
        assert sum(results) == 7
        assert await session.scalar(select(func.count()).select_from(RateEvent)) == 7


async def test_old_events_are_pruned_and_the_database_clock_is_the_default(session_factory):
    async with temp_business(session_factory) as (_, session, bid):
        token = await TokenRepository(session).issue(bid, "pwa")
        limiter = RateLimiter(session, ContentBuLimits())
        await limiter.check(token.token_id, "capture", T0)
        await limiter.check(token.token_id, "capture", T0 + dt.timedelta(hours=3))  # prunes the first
        assert await session.scalar(select(func.count()).select_from(RateEvent)) == 1
        await limiter.check(token.token_id, "generation")  # no explicit time: the database clock
        stamped = await session.scalar(select(RateEvent.created_at).where(RateEvent.kind == "generation"))
        assert abs((stamped - dt.datetime.now(dt.UTC)).total_seconds()) < 60


# -- HTTP level -----------------------------------------------------------------------------


def _client(session_factory, fakes, token, limits):
    app = create_app(session_factory, component_factory=fakes.factory, limits=limits)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://t", headers=bearer(token)
    )


async def test_the_31st_capture_in_an_hour_gets_429_and_calls_nebius_zero_times(session_factory):
    async with temp_business(session_factory) as (_, session, bid):
        fakes = FakeComponents()
        token = await issue_token(session_factory, bid, "pwa")
        async with _client(session_factory, fakes, token, ContentBuLimits()) as client:
            for i in range(30):
                res = await client.post(f"/api/businesses/{bid}/captures", json={"content": f"note {i}"})
                assert res.status_code == 201
            calls = fakes.nebius_calls
            blocked = await client.post(f"/api/businesses/{bid}/captures", json={"content": "note 30"})
        assert blocked.status_code == 429
        body = blocked.json()
        assert body["limit"] == "captures" and 1 <= body["retry_after_s"] <= HOUR
        assert blocked.headers["retry-after"] == str(body["retry_after_s"])
        assert "30 per hour" in body["detail"] and "minute" in body["detail"]
        assert fakes.nebius_calls == calls  # refused before any Nebius work
        assert len(await _count_captures(session_factory, bid)) == 30  # and nothing stored


async def _count_captures(session_factory, bid):
    from contentbu.repository import ContentRepository

    async with session_factory() as s:
        return await ContentRepository(s).list_captures(bid)


async def test_a_discarded_personal_capture_still_consumes_a_slot(session_factory):
    async with temp_business(session_factory) as (_, session, bid):
        fakes = FakeComponents(classification=Classification.PERSONAL)
        token = await issue_token(session_factory, bid, "pwa")
        async with _client(session_factory, fakes, token, ContentBuLimits(captures_per_hour=2)) as client:
            url = f"/api/businesses/{bid}/captures"
            assert (await client.post(url, json={"content": "my kid"})).json()["discarded_count"] == 1
            assert (await client.post(url, json={"content": "my kid"})).json()["discarded_count"] == 2
            assert (await client.post(url, json={"content": "my kid"})).status_code == 429
        assert fakes.classifier.call_count == 2


async def _draft_post(session_factory, repo, bid):
    out = await submit_capture(
        CaptureDeps(repo, FakeComponents().classifier, FakeIdeaGenerator()), bid, "Taxes are due on 15", False,
        CaptureOrigin(),
    )
    pack = load_style_pack("professional-services")
    generator = FakeGenerator([RawPost(post_text="Taxes are due.", claims=[RawClaim(text="Taxes are due", source_capture_id=str(out.idea.captures[0].id))])])
    res = await generate_content(GenerationDeps(repo, generator, FakeLLMReviewer(), pack), bid, out.idea.id, "linkedin")
    return out.idea, res.post


async def test_edits_and_generations_share_the_generation_budget(session_factory):
    async with temp_business(session_factory) as (repo, session, bid):
        idea, post = await _draft_post(session_factory, repo, bid)
        second = await repo.add_idea(bid, IdeaInput(title="Another", capture_ids=tuple(c.id for c in idea.captures)))
        fakes = FakeComponents(generator=FakeGenerator(default=RawPost(post_text="Hello.", claims=[])))
        token = await issue_token(session_factory, bid, "pwa")
        async with _client(session_factory, fakes, token, ContentBuLimits(generations_per_hour=2)) as client:
            edit = await client.put(f"/api/businesses/{bid}/posts/{post.id}", json={"post_text": "Edited once."})
            assert edit.status_code == 200  # an edit re-runs the LLM review: it spends a slot
            gen = await client.post(f"/api/businesses/{bid}/ideas/{second.id}/generate", json={"network": "linkedin"})
            assert gen.status_code == 200
            blocked = await client.put(f"/api/businesses/{bid}/posts/{post.id}", json={"post_text": "Edited twice."})
            assert blocked.status_code == 429 and blocked.json()["limit"] == "generations"
            calls = fakes.nebius_calls
            again = await client.post(f"/api/businesses/{bid}/ideas/{second.id}/generate", json={"network": "linkedin"})
            assert again.status_code == 429
        assert fakes.nebius_calls == calls
        assert fakes.reviewer.call_count == 2  # the one edit and the one generation


async def test_actions_without_nebius_never_consume_a_slot(session_factory):
    async with temp_business(session_factory) as (repo, session, bid):
        idea, post = await _draft_post(session_factory, repo, bid)
        spare = await repo.add_idea(bid, IdeaInput(title="Spare", capture_ids=tuple(c.id for c in idea.captures)))
        fakes = FakeComponents()
        token = await issue_token(session_factory, bid, "pwa")
        async with _client(session_factory, fakes, token, ContentBuLimits(captures_per_hour=1, generations_per_hour=1)) as client:
            base = f"/api/businesses/{bid}"
            for _ in range(4):
                assert (await client.put(f"{base}/profile", json={"name": "Capture Co"})).status_code == 200
            assert (await client.post(f"{base}/posts/{post.id}/approve")).status_code == 200
            assert (await client.post(f"{base}/posts/{post.id}/post")).status_code == 200
            assert (await client.post(f"{base}/ideas/{spare.id}/reject")).status_code == 200
        assert await session.scalar(select(func.count()).select_from(RateEvent)) == 0
        assert fakes.nebius_calls == 0


async def test_capture_and_generation_budgets_are_independent_and_per_token(session_factory):
    async with temp_business(session_factory) as (repo, session, bid):
        idea, post = await _draft_post(session_factory, repo, bid)
        fakes = FakeComponents()
        t1 = await issue_token(session_factory, bid, "pwa")
        t2 = await issue_token(session_factory, bid, "pwa")
        limits = ContentBuLimits(captures_per_hour=1, generations_per_hour=5)
        async with _client(session_factory, fakes, t1, limits) as c1:
            url = f"/api/businesses/{bid}/captures"
            assert (await c1.post(url, json={"content": "a"})).status_code == 201
            assert (await c1.post(url, json={"content": "b"})).status_code == 429
            # Generations still have room on the same token.
            assert (await c1.put(f"/api/businesses/{bid}/posts/{post.id}", json={"post_text": "Edited."})).status_code == 200
        async with _client(session_factory, fakes, t2, limits) as c2:
            assert (await c2.post(url, json={"content": "c"})).status_code == 201  # another token, own budget
