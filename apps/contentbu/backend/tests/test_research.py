"""Construction tasks 4.1 and 4.2: add research to a photo idea, and the combined photo and research post.

Fakes only, real test Postgres, no network. Businesses are fictional (``Photo Test Contractor``, license ``0000000``).
"""
from __future__ import annotations

import re
from contextlib import asynccontextmanager

import httpx
import pytest
from capture_support import FakeComponents, bearer, issue_token
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from agentbu.testing.number_oracle import oracle_uncovered
from photo_support import make_image, temp_construction_business
from sqlalchemy import func, select

from contentbu.api.app import create_app
from contentbu.components import FakeGenerator, FakeLLMReviewer
from contentbu.limits import ContentBuLimits
from agentbu.models import RateEvent
from agentbu.origin import SEARCH_ENGINES
from agentbu.repository import CaptureInput
from contentbu.repository import IdeaInput
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import GenerationDeps, InvalidTransitionError, approve_post, generate_content
from contentbu.services.research import (
    REASON_ALREADY_ATTACHED,
    REASON_NOT_BUSINESS,
    REASON_PHOTO,
    REASON_SEARCH_QUERY,
    ResearchCandidate,
    ineligible_reason,
)
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("construction")
LINE = "CSLB Lic. #0000000"
JPEG = make_image("JPEG", exif=False)
SOURCE = ({"url": "https://www.energy.example.gov/rebates", "title": "Heat pump rebates"},)


def _photo(note="Installed a heat pump", description="A white outdoor heat pump unit beside a house wall.") -> CaptureInput:
    return CaptureInput(
        content=f"Owner's note: {note}\n\nWhat the photo shows: {description}",
        media_type="photo",
        owner_note=note,
        photo_description=description,
        photo_jpeg=JPEG,
    )


def _research(content="The state rebate for a heat pump is up to $1,500.", **kw) -> CaptureInput:
    return CaptureInput(
        content=content,
        source_type=kw.pop("source_type", "mcp"),
        origin_app=kw.pop("origin_app", "ChatGPT"),
        source_url=SOURCE[0]["url"],
        source_title=SOURCE[0]["title"],
        sources=SOURCE,
        **kw,
    )


def _client(session_factory, fakes=None) -> tuple[httpx.AsyncClient, FakeComponents]:
    fakes = fakes or FakeComponents()
    app = create_app(session_factory, component_factory=fakes.factory, limits=ContentBuLimits())
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t"), fakes


async def _attach(client, token, bid, idea_id, capture_id):
    return await client.post(
        f"/api/businesses/{bid}/ideas/{idea_id}/captures", json={"capture_id": str(capture_id)}, headers=bearer(token)
    )


async def _rate_events(session_factory) -> int:
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(RateEvent)) or 0


# -- 4.1: the eligibility rule, pure ---------------------------------------------------------------------------------
@settings(max_examples=200)
@given(
    media=st.sampled_from(["", "photo"]),
    source_type=st.sampled_from(["manual", "mcp", "extension"]),
    app=st.sampled_from(["", "ChatGPT", "Google", " google ", "bing", "Chrome"]),
    attached=st.booleans(),
)
def test_a_capture_is_research_only_when_it_is_not_a_photo_not_a_query_and_not_attached(media, source_type, app, attached):
    reason = ineligible_reason(ResearchCandidate(media, source_type, app, "business_relevant"), attached)
    is_query = source_type == "extension" and app.strip().casefold() in SEARCH_ENGINES
    if media == "photo":
        assert reason == REASON_PHOTO
    elif is_query:
        assert reason == REASON_SEARCH_QUERY
    elif attached:
        assert reason == REASON_ALREADY_ATTACHED
    else:
        assert reason is None


def test_a_capture_that_is_not_business_relevant_is_refused():
    assert ineligible_reason(ResearchCandidate("", "manual", "", "personal"), False) == REASON_NOT_BUSINESS


# -- 4.1: the route --------------------------------------------------------------------------------------------------
async def test_attaching_research_links_it_to_the_idea_and_costs_nothing(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        research = await repo.add_capture(bid, _research())
        idea = await repo.add_idea(bid, IdeaInput(title="Heat pumps", capture_ids=(photo.id,)))
        token = await issue_token(session_factory, bid)
        client, fakes = _client(session_factory)
        events = await _rate_events(session_factory)
        async with client:
            res = await _attach(client, token, bid, idea.id, research.id)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["id"] == str(idea.id) and body["status"] == "new"
        assert {c["id"] for c in body["captures"]} == {str(photo.id), str(research.id)}
        assert fakes.nebius_calls == 0  # no model is called
        assert await _rate_events(session_factory) == events  # and no rate slot is used
        # The stored idea lists both captures.
        stored = await repo.get_idea(bid, idea.id)
        assert {c.id for c in stored.captures} == {photo.id, research.id}


async def test_every_refusal_stores_nothing(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        other_photo = await repo.add_capture(bid, _photo("Another job"))
        query = await repo.add_capture(
            bid, CaptureInput(content="heat pump rebate", source_type="extension", origin_app="Google", verified=False)
        )
        research = await repo.add_capture(bid, _research())
        idea = await repo.add_idea(bid, IdeaInput(title="Heat pumps", capture_ids=(photo.id, research.id)))
        token = await issue_token(session_factory, bid)
        client, fakes = _client(session_factory)
        async with client:
            for capture, reason in (
                (other_photo, "photo"),
                (query, "search_query"),
                (research, "already_attached"),
            ):
                res = await _attach(client, token, bid, idea.id, capture.id)
                assert res.status_code == 422, res.text
                assert res.json()["code"] == "research_not_eligible" and res.json()["reason"] == reason
        stored = await repo.get_idea(bid, idea.id)
        assert {c.id for c in stored.captures} == {photo.id, research.id}
        assert fakes.nebius_calls == 0


async def test_research_can_only_be_added_while_the_idea_is_new(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        research = await repo.add_capture(bid, _research())
        used = await repo.add_idea(bid, IdeaInput(title="Used", capture_ids=(photo.id,), status="used"))
        rejected = await repo.add_idea(bid, IdeaInput(title="Rejected", capture_ids=(photo.id,), status="rejected"))
        token = await issue_token(session_factory, bid)
        client, _ = _client(session_factory)
        async with client:
            for idea, current in ((used, "used"), (rejected, "rejected")):
                res = await _attach(client, token, bid, idea.id, research.id)
                assert res.status_code == 409 and res.json()["code"] == "conflict"
                assert res.json()["current_status"] == current
        assert {c.id for c in (await repo.get_idea(bid, used.id)).captures} == {photo.id}


async def test_another_business_capture_or_idea_is_a_plain_404(session_factory):
    async with temp_construction_business(session_factory, "Mine") as (repo, _s, bid):
        async with temp_construction_business(session_factory, "Theirs") as (their_repo, _t, their_bid):
            photo = await repo.add_capture(bid, _photo())
            idea = await repo.add_idea(bid, IdeaInput(title="Mine", capture_ids=(photo.id,)))
            theirs = await their_repo.add_capture(their_bid, _research())
            their_photo = await their_repo.add_capture(their_bid, _photo("Theirs"))
            their_idea = await their_repo.add_idea(their_bid, IdeaInput(title="Theirs", capture_ids=(their_photo.id,)))
            token = await issue_token(session_factory, bid)
            their_token = await issue_token(session_factory, their_bid)
            client, _ = _client(session_factory)
            async with client:
                foreign_capture = await _attach(client, token, bid, idea.id, theirs.id)
                foreign_idea = await _attach(client, token, bid, their_idea.id, theirs.id)
                # The other business's token reaches only its own routes.
                wrong_business = await _attach(client, their_token, bid, idea.id, theirs.id)
                no_token = await client.post(
                    f"/api/businesses/{bid}/ideas/{idea.id}/captures", json={"capture_id": str(theirs.id)}
                )
            for res in (foreign_capture, foreign_idea, wrong_business):
                assert res.status_code == 404 and res.json() == {"detail": "Not found", "code": "not_found"}
            assert no_token.status_code == 401
            assert {c.id for c in (await repo.get_idea(bid, idea.id)).captures} == {photo.id}
            assert {c.id for c in (await their_repo.get_idea(their_bid, their_idea.id)).captures} == {their_photo.id}


async def test_the_body_must_be_exactly_a_capture_id(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        idea = await repo.add_idea(bid, IdeaInput(title="Heat pumps", capture_ids=(photo.id,)))
        token = await issue_token(session_factory, bid)
        client, _ = _client(session_factory)
        async with client:
            for body in ({}, {"capture_id": "nope"}, {"capture_id": str(photo.id), "idea_id": "x"}):
                res = await client.post(
                    f"/api/businesses/{bid}/ideas/{idea.id}/captures", json=body, headers=bearer(token)
                )
                assert res.status_code == 422 and res.json()["code"] == "validation"


async def test_a_capture_from_private_capture_and_an_unverified_page_are_research(session_factory):
    """Private capture sends a ``manual`` capture with a link; the extension sends pages: both can be attached."""
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        private = await repo.add_capture(
            bid, CaptureInput(content="Note from a pasted text.", source_url="https://example.com/a", source_title="A")
        )
        page = await repo.add_capture(
            bid, CaptureInput(content="A page.", source_type="extension", origin_app="Chrome", verified=False)
        )
        idea = await repo.add_idea(bid, IdeaInput(title="Heat pumps", capture_ids=(photo.id,)))
        token = await issue_token(session_factory, bid)
        client, _ = _client(session_factory)
        async with client:
            assert (await _attach(client, token, bid, idea.id, private.id)).status_code == 200
            assert (await _attach(client, token, bid, idea.id, page.id)).status_code == 200


async def test_two_requests_for_the_same_capture_attach_it_once(session_factory):
    import asyncio

    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        research = await repo.add_capture(bid, _research())
        idea = await repo.add_idea(bid, IdeaInput(title="Heat pumps", capture_ids=(photo.id,)))
        token = await issue_token(session_factory, bid)
        client, _ = _client(session_factory)
        async with client:
            results = await asyncio.gather(*(_attach(client, token, bid, idea.id, research.id) for _ in range(2)))
        assert sorted(r.status_code for r in results) == [200, 422]
        assert len((await repo.get_idea(bid, idea.id)).captures) == 2


# -- 4.1: generation receives both captures --------------------------------------------------------------------------
async def _generate(repo, bid, idea_id, generator, network="instagram"):
    return await generate_content(GenerationDeps(repo, generator, FakeLLMReviewer(), PACK), bid, idea_id, network)


def _texts(en: str, es: str) -> dict[str, str]:
    return {"en": f"{en}\n{LINE}", "es": f"{es}\n{LINE}"}


async def test_generation_receives_the_photo_and_the_attached_research(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        research = await repo.add_capture(bid, _research())
        idea = await repo.add_idea(bid, IdeaInput(title="Heat pumps", capture_ids=(photo.id,)))
        token = await issue_token(session_factory, bid)
        client, _ = _client(session_factory)
        async with client:
            assert (await _attach(client, token, bid, idea.id, research.id)).status_code == 200
        generator = FakeGenerator(default=RawPost(texts=_texts("A heat pump.", "Una bomba de calor."), claims=[]))
        await _generate(repo, bid, idea.id, generator)
        (call,) = generator.calls
        assert {c.id for c in call.captures} == {photo.id, research.id}
        by_id = {c.id: c for c in call.captures}
        assert by_id[photo.id].media_type == "photo" and by_id[research.id].media_type == ""
        assert by_id[research.id].verified and by_id[research.id].sources[0].url == SOURCE[0]["url"]


# -- 4.2: the combined post --------------------------------------------------------------------------------------------
@asynccontextmanager
async def _combined(session_factory, research_input, claims_for):
    """A photo idea with research attached through the API, then a post from fake generator output.

    Yields ``(repo, business_id, photo, research, result)`` while the fictional business still exists."""
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        research = await repo.add_capture(bid, research_input)
        idea = await repo.add_idea(bid, IdeaInput(title="Heat pumps", capture_ids=(photo.id,)))
        token = await issue_token(session_factory, bid)
        client, _ = _client(session_factory)
        async with client:
            assert (await _attach(client, token, bid, idea.id, research.id)).status_code == 200
        generator = FakeGenerator(default=RawPost(
            texts=_texts("We installed a heat pump. A rebate of up to $1,500 may apply.",
                         "Instalamos una bomba de calor. Puede haber un reembolso de hasta $1.500."),
            claims=claims_for(photo.id, research.id),
        ))
        result = await _generate(repo, bid, idea.id, generator)
        yield repo, bid, photo, research, result


def _both_claims(photo_id, research_id):
    return [
        RawClaim(text="We installed a heat pump at this job.", source_capture_id=str(photo_id)),
        RawClaim(text="The state rebate for a heat pump is up to $1,500.", source_capture_id=str(research_id)),
    ]


async def test_a_verified_rebate_figure_is_covered_by_the_claim_that_cites_the_research(session_factory):
    async with _combined(session_factory, _research(), _both_claims) as (repo, bid, photo, research, result):
        post = result.post
        assert post.photo_capture_id == photo.id  # the post shows the photo
        assert {(c.text, c.source_capture_id) for c in post.claims} == {
            ("We installed a heat pump at this job.", photo.id),
            ("The state rebate for a heat pump is up to $1,500.", research.id),
        }
        # The figure is covered. "never_a_price" (now on for ContentBu) still reads "$1,500" as money, so only it fails.
        assert [f.check for f in post.failed_checks] == ["never_a_price"]


async def test_an_unverified_research_capture_leaves_the_figure_uncovered_and_blocks_approval(session_factory):
    unverified = CaptureInput(
        content="The state rebate for a heat pump is up to $1,500.",
        source_type="extension",
        origin_app="Chrome",
        verified=False,
    )
    async with _combined(session_factory, unverified, _both_claims) as (repo, bid, _photo_cap, _research_cap, result):
        post = result.post
        assert not post.deterministic_compliant
        failure = next(f for f in post.failed_checks if f.check == "number_coverage")
        assert "$1,500" in failure.data["unverified_numbers"], failure.data
        with pytest.raises(InvalidTransitionError):
            await approve_post(repo, bid, post.id)


async def test_a_figure_cited_only_to_the_photo_note_is_not_a_rebate_claim(session_factory):
    """The photo's own text has no figure: a rebate claim citing the photo still covers digits only through its own text."""
    def claims(photo_id, research_id):
        return [RawClaim(text="We installed a heat pump at this job.", source_capture_id=str(photo_id))]
    async with _combined(session_factory, _research(), claims) as (_repo, _bid, _p, _r, result):
        assert not result.post.deterministic_compliant  # the figure is in the texts but in no claim
        assert [c.text for c in result.post.claims] == ["We installed a heat pump at this job."]


# Feature: construction, Property K4 (with attached research)
# **Validates: Requirements 7.4, 7.5, 11.4**
_FIGURES = st.sampled_from(["$1,500", "$1.500", "1,500", "20%", "3", "$300", "12"])


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
@given(
    figure=_FIGURES,
    research_verified=st.booleans(),
    claim_cites=st.sampled_from(["research", "photo", "none"]),
    in_both_texts=st.booleans(),
)
async def test_k4_with_attached_research_a_figure_is_covered_only_by_a_claim_on_a_verified_capture(
    session_factory, figure, research_verified, claim_cites, in_both_texts
):
    research_input = CaptureInput(
        content=f"The rebate is {figure} for a heat pump.",
        source_type="mcp" if research_verified else "extension",
        origin_app="ChatGPT" if research_verified else "Chrome",
        sources=SOURCE if research_verified else (),
        source_url=SOURCE[0]["url"] if research_verified else "",
        verified=research_verified,
    )

    def claims(photo_id, research_id):
        cited = {"research": research_id, "photo": photo_id}.get(claim_cites)
        return [RawClaim(text=f"The rebate is {figure} for a heat pump.", source_capture_id=str(cited))] if cited else []

    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo = await repo.add_capture(bid, _photo())
        research = await repo.add_capture(bid, research_input)
        idea = await repo.add_idea(bid, IdeaInput(title="Heat pumps", capture_ids=(photo.id,)))
        token = await issue_token(session_factory, bid)
        client, _ = _client(session_factory)
        async with client:
            assert (await _attach(client, token, bid, idea.id, research.id)).status_code == 200
        en = f"A rebate of {figure} may apply."
        es = f"Puede haber un reembolso de {figure}." if in_both_texts else "Puede haber un reembolso."
        generator = FakeGenerator(default=RawPost(texts=_texts(en, es), claims=claims(photo.id, research.id)))
        post = (await _generate(repo, bid, idea.id, generator)).post
        # Every retained claim cites a capture of this business.
        assert {c.source_capture_id for c in post.claims} <= {photo.id, research.id}
        covered = [c.text for c in post.claims if c.source_capture_id == photo.id or research_verified]
        caption_outside_the_line = post.caption.replace(LINE, " ")
        expected_uncovered = oracle_uncovered(caption_outside_the_line, covered)
        # Only the number check is under test; "never_a_price" may also read the figure as money.
        failed = {f.check for f in post.failed_checks} - {"never_a_price"}
        assert (not failed) == (not expected_uncovered), (figure, research_verified, claim_cites)
        # A figure written in a text and cited by no verified claim can never be approved.
        if expected_uncovered:
            assert re.search(r"\d", caption_outside_the_line)
            with pytest.raises(InvalidTransitionError):
                await approve_post(repo, bid, post.id)
