"""Add a source to an existing capture (capture spec task 3.7, Requirement 11.5). Fakes only."""

from __future__ import annotations

from uuid import uuid4

import httpx
import pytest
from capture_support import FakeComponents, bearer, issue_token, temp_business

from contentbu.api.app import create_app
from contentbu.components import FakeGenerator, FakeIdeaGenerator, FakeLLMReviewer
from contentbu.components.protocols import Classification
from contentbu.origin import CaptureOrigin, SourceLink
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import CaptureDeps, GenerationDeps, generate_content, submit_capture
from contentbu.style.loader import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")
POST_TEXT = "Pay 40 now."


async def _blocked_post(session_factory, repo, bid, origin):
    fakes = FakeComponents()
    out = await submit_capture(
        CaptureDeps(repo, fakes.classifier, FakeIdeaGenerator()), bid, "Rate is 40 percent.", False, origin
    )
    cap = out.idea.captures[0]
    generator = FakeGenerator([RawPost(post_text=POST_TEXT, claims=[RawClaim(text="Pay 40", source_capture_id=str(cap.id))])])
    res = await generate_content(GenerationDeps(repo, generator, FakeLLMReviewer(), PACK), bid, out.idea.id, "linkedin")
    return cap, res.post


def _client(session_factory, token):
    app = create_app(session_factory, component_factory=FakeComponents().factory)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://t", headers=bearer(token)
    )


async def test_adding_a_source_unblocks_the_post_that_was_blocked_by_that_capture(session_factory):
    async with temp_business(session_factory) as (repo, _, bid):
        cap, post = await _blocked_post(
            session_factory, repo, bid, CaptureOrigin(source_type="mcp", origin_app="Claude")
        )
        assert cap.verified is False
        assert post.deterministic_compliant is False
        assert post.failed_checks[0].data["unverified_numbers"] == ["40"]

        token = await issue_token(session_factory, bid, "pwa")
        async with _client(session_factory, token) as client:
            refused = await client.post(f"/api/businesses/{bid}/posts/{post.id}/approve")
            assert refused.status_code == 409  # the Approve gate is closed

            res = await client.post(
                f"/api/businesses/{bid}/captures/{cap.id}/sources",
                json={"sources": [{"url": "https://www.irs.gov/x", "title": "IRS"}]},
            )
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["verified"] is True and body["content"] == "Rate is 40 percent."
            assert (body["source_url"], body["source_title"]) == ("https://www.irs.gov/x", "IRS")
            assert body["sources"] == [{"url": "https://www.irs.gov/x", "title": "IRS"}]

            post_now = (await client.get(f"/api/businesses/{bid}/posts/{post.id}")).json()
            assert post_now["deterministic_compliant"] is True and post_now["failed_checks"] == []
            assert post_now["claims"][0]["source"]["verified"] is True
            approved = await client.post(f"/api/businesses/{bid}/posts/{post.id}/approve")
            assert approved.status_code == 200 and approved.json()["status"] == "approved"


async def test_more_links_are_appended_duplicates_are_skipped_and_the_first_stays_first(session_factory):
    async with temp_business(session_factory) as (repo, _, bid):
        out = await submit_capture(
            CaptureDeps(repo, FakeComponents().classifier, FakeIdeaGenerator()), bid, "note", False,
            CaptureOrigin(source_type="mcp", sources=(SourceLink("https://a.com/1", "One"),)),
        )
        cap = out.idea.captures[0]
        token = await issue_token(session_factory, bid, "pwa")
        async with _client(session_factory, token) as client:
            res = await client.post(
                f"/api/businesses/{bid}/captures/{cap.id}/sources",
                json={"sources": [{"url": "https://a.com/1", "title": "dup"}, {"url": "https://b.com/2", "title": "Two"}]},
            )
        body = res.json()
        assert [s["url"] for s in body["sources"]] == ["https://a.com/1", "https://b.com/2"]
        assert (body["source_url"], body["source_title"]) == ("https://a.com/1", "One")


async def test_a_search_query_capture_stays_unverified(session_factory):
    async with temp_business(session_factory) as (repo, _, bid):
        out = await submit_capture(
            CaptureDeps(repo, FakeComponents().classifier, FakeIdeaGenerator()), bid, "how to file 1099-NEC", False,
            CaptureOrigin(source_type="extension", origin_app="Google"),
        )
        cap = out.idea.captures[0]
        token = await issue_token(session_factory, bid, "pwa")
        async with _client(session_factory, token) as client:
            res = await client.post(
                f"/api/businesses/{bid}/captures/{cap.id}/sources",
                json={"sources": [{"url": "https://www.irs.gov/x"}]},
            )
        assert res.status_code == 200
        assert res.json()["verified"] is False and len(res.json()["sources"]) == 1


async def test_another_business_gets_404_unsafe_links_422_and_no_token_401(session_factory):
    async with temp_business(session_factory, "Src A") as (repo, _, a):
        async with temp_business(session_factory, "Src B") as (_, _, b):
            out = await submit_capture(
                CaptureDeps(repo, FakeComponents().classifier, FakeIdeaGenerator()), a, "note", False,
                CaptureOrigin(source_type="mcp"),
            )
            cap = out.idea.captures[0]
            token_a = await issue_token(session_factory, a, "pwa")
            token_b = await issue_token(session_factory, b, "pwa")
            link = {"sources": [{"url": "https://www.irs.gov/x"}]}
            async with _client(session_factory, token_b) as client:
                # B's own path with A's capture id, and A's path with B's token.
                assert (await client.post(f"/api/businesses/{b}/captures/{cap.id}/sources", json=link)).status_code == 404
                assert (await client.post(f"/api/businesses/{a}/captures/{cap.id}/sources", json=link)).status_code == 404
                assert (await client.post(f"/api/businesses/{b}/captures/{uuid4()}/sources", json=link)).status_code == 404
            async with _client(session_factory, token_a) as client:
                bad = await client.post(
                    f"/api/businesses/{a}/captures/{cap.id}/sources",
                    json={"sources": [{"url": "javascript:alert('XSECRETX')"}]},
                )
                assert bad.status_code == 422 and "XSECRETX" not in bad.text
                empty = await client.post(f"/api/businesses/{a}/captures/{cap.id}/sources", json={"sources": []})
                assert empty.status_code == 422
            async with _client(session_factory, "x") as client:
                assert (await client.post(f"/api/businesses/{a}/captures/{cap.id}/sources", json=link)).status_code == 401
            # Nothing changed on the capture.
            (row,) = await repo.list_captures(a)
            assert row.verified is False and row.sources == []


async def test_adding_a_source_costs_no_rate_slot_and_no_nebius_call(session_factory):
    from contentbu.limits import AppLimits
    from sqlalchemy import func, select

    from contentbu.models import RateEvent

    async with temp_business(session_factory) as (repo, session, bid):
        fakes = FakeComponents()
        out = await submit_capture(
            CaptureDeps(repo, fakes.classifier, fakes.ideas), bid, "note", False, CaptureOrigin(source_type="mcp")
        )
        calls = fakes.nebius_calls
        token = await issue_token(session_factory, bid, "pwa")
        app = create_app(session_factory, component_factory=fakes.factory, limits=AppLimits(captures_per_hour=1, generations_per_hour=1))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", headers=bearer(token)) as client:
            for i in range(3):
                res = await client.post(
                    f"/api/businesses/{bid}/captures/{out.idea.captures[0].id}/sources",
                    json={"sources": [{"url": f"https://a.com/{i}"}]},
                )
                assert res.status_code == 200
        assert fakes.nebius_calls == calls
        assert await session.scalar(select(func.count()).select_from(RateEvent)) == 0
