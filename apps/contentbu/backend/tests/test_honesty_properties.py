"""Property tests C9, C10 and C11 of the capture spec (fakes only).

C9  - A search query never becomes evidence.
C10 - Unverified captures cannot cover numbers.
C11 - Idea numbers come from the capture.
"""

from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest
from capture_support import NUMBER_RE, numbers_in, temp_business
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import update

from agentbu.checks import NumberCoverageCheck
from contentbu.components import (
    Classification,
    FakeClassifier,
    FakeGenerator,
    FakeIdeaGenerator,
    FakeLLMReviewer,
    IdeaConcept,
)
from contentbu.components.fakes import canned_post
from agentbu.models import Capture
from agentbu.origin import CaptureOrigin, SourceLink
from agentbu.repository import CaptureInput
from contentbu.repository import IdeaInput
from agentbu.schemas import RetainedClaim
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import (
    CaptureDeps,
    EditDeps,
    GenerationDeps,
    edit_post,
    generate_content,
    submit_capture,
)
from contentbu.claims import SEARCH_QUERY_REASON
from contentbu.services.idea_guard import fallback_idea
from contentbu.pack import load_style_pack
from agentbu.style.types import Network

pytestmark = pytest.mark.integration

NOW = dt.datetime(2026, 11, 8, 12, 0, tzinfo=dt.UTC)
PACK = load_style_pack("professional-services")
NETWORK = Network(slug="linkedin", display_name="LinkedIn", max_length=3000)

_words = st.sampled_from(["tax", "quarterly", "deadline", "rule", "IRS", "form", "file", "pay"])
_nums = st.sampled_from(["1", "15", "40", "2025", "2026", "1040", "9", "505", "0042", "100"])
# "prose with numbers": words and numbers separated by spaces.
_prose = st.lists(st.one_of(_words, _nums), min_size=1, max_size=8).map(" ".join)


def _capture_deps(repo, ideas):
    return CaptureDeps(repo, FakeClassifier(default=Classification.BUSINESS_RELEVANT), ideas)


# --------------------------------------------------------------------------------
# C11: idea numbers come from the capture
# --------------------------------------------------------------------------------

_idea = st.builds(IdeaConcept, title=_prose, summary=_prose | st.just(""))


# Feature: capture, Property C11: Idea numbers come from the capture
# Validates: Requirements 12.1, 12.2, 10.11
@settings(max_examples=100, deadline=None)
@given(
    content=_prose,
    link_title=_prose | st.just(""),
    channel=st.sampled_from(["manual", "mcp", "extension", "query"]),
    first=_idea,
    second=_idea,
)
async def test_c11_idea_numbers_come_from_the_capture(
    session_factory, content, link_title, channel, first, second
):
    async with temp_business(session_factory) as (repo, _, bid):
        if channel == "manual":
            link_title = ""  # a manual capture carries no source link, so no link title
        if channel == "query":
            origin = CaptureOrigin(
                source_type="extension", origin_app="Google",
                sources=(SourceLink("https://www.google.com/search?q=x", link_title),),
            )
        elif channel == "manual":
            origin = CaptureOrigin()
        else:
            origin = CaptureOrigin(
                source_type=channel, origin_app="Claude",
                sources=(SourceLink("https://irs.gov/p", link_title),),
            )
        ideas = FakeIdeaGenerator([first, second])
        out = await submit_capture(_capture_deps(repo, ideas), bid, content, False, origin, now=NOW)
        stored = out.idea
        allowed = numbers_in(content, link_title)

        # Whatever the model said, the stored idea has only numbers from the capture.
        assert numbers_in(stored.title, stored.summary) <= allowed
        assert 1 <= ideas.call_count <= 2
        kind = "search_query" if channel == "query" else "research"
        assert all(k == kind for k, _ in ideas.requests)

        first_bad = sorted(numbers_in(first.title, first.summary) - allowed)
        second_bad = numbers_in(second.title, second.summary) - allowed
        if not first_bad:  # a clean first idea is used as is, with one call
            assert ideas.call_count == 1
            assert (stored.title, stored.summary) == (first.title, first.summary)
        else:  # one retry that names the invented numbers
            assert ideas.call_count == 2
            assert ideas.requests[1][1] == tuple(n for n in dict.fromkeys(NUMBER_RE.findall(f"{first.title}\n{first.summary}")) if n not in allowed)
            if not second_bad:
                assert (stored.title, stored.summary) == (second.title, second.summary)
            else:  # two bad ideas: first line of the capture, empty summary
                expected = fallback_idea(content, search_query=channel == "query")
                assert (stored.title, stored.summary) == (expected.title, "")
                assert len(stored.title) <= 80


# --------------------------------------------------------------------------------
# C10: unverified captures cannot cover numbers
# --------------------------------------------------------------------------------

_claim = st.builds(
    lambda text, verified: RetainedClaim(text=text, source_capture_id=uuid4(), verified=verified),
    _prose,
    st.booleans(),
)


# Feature: capture, Property C10: Unverified captures cannot cover numbers
# Validates: Requirements 11.1, 11.2, 10.10
@settings(max_examples=200, deadline=None)
@given(claims=st.lists(_claim, max_size=6), post=_prose)
def test_c10_number_coverage_counts_only_verified_claims(claims, post):
    result = NumberCoverageCheck().check(post, claims, NETWORK)
    verified_numbers = numbers_in(*(c.text for c in claims if c.verified))
    unverified_numbers = numbers_in(*(c.text for c in claims if not c.verified))
    uncovered = [n for n in dict.fromkeys(NUMBER_RE.findall(post)) if n not in verified_numbers]

    assert result.passed is (not uncovered)
    if uncovered:
        assert result.data["numbers"] == uncovered
        only_unverified = [n for n in uncovered if n in unverified_numbers]
        if only_unverified:
            assert result.data["unverified_numbers"] == only_unverified
        else:
            assert "unverified_numbers" not in result.data
    else:
        assert result.data == {}


# Feature: capture, Property C10: Unverified captures cannot cover numbers
@settings(max_examples=100, deadline=None)
@given(
    sourced_text=_prose,
    unsourced_text=_prose,
    post=_prose,
    cite_sourced=st.booleans(),
    cite_unsourced=st.booleans(),
)
async def test_c10_through_generation_and_the_edit_that_follows(
    session_factory, sourced_text, unsourced_text, post, cite_sourced, cite_unsourced
):
    async with temp_business(session_factory) as (repo, session, bid):
        deps = _capture_deps(repo, FakeIdeaGenerator(default=IdeaConcept(title="Idea")))
        sourced = (
            await submit_capture(
                deps, bid, sourced_text, False,
                CaptureOrigin(source_type="mcp", origin_app="Claude",
                              sources=(SourceLink("https://irs.gov/a", "IRS"),)),
                now=NOW,
            )
        ).idea
        unsourced = (
            await submit_capture(
                deps, bid, unsourced_text, False,
                CaptureOrigin(source_type="mcp", origin_app="Claude"), now=NOW,
            )
        ).idea
        sourced_id = sourced.captures[0].id
        unsourced_id = unsourced.captures[0].id
        assert sourced.captures[0].verified is True
        assert unsourced.captures[0].verified is False

        cited = ([sourced_id] if cite_sourced else []) + ([unsourced_id] if cite_unsourced else [])
        claims = [
            RawClaim(text=text, source_capture_id=str(cid))
            for text, cid in ((sourced_text, sourced_id), (unsourced_text, unsourced_id))
            if cid in cited
        ]
        generator = FakeGenerator([RawPost(post_text=post, claims=claims)])
        res = await generate_content(
            GenerationDeps(repo, generator, FakeLLMReviewer(), PACK), bid, sourced.id, "linkedin"
        )

        covered = numbers_in(sourced_text) if cite_sourced else set()
        uncovered = [n for n in dict.fromkeys(NUMBER_RE.findall(post)) if n not in covered]
        assert res.post.deterministic_compliant is (not uncovered)

        if uncovered:
            # Adding a source (here: marking the capture verified) lets the post pass the re-check.
            await session.execute(update(Capture).where(Capture.id == unsourced_id).values(verified=True))
            await session.commit()
            edited = await edit_post(
                EditDeps(repo, FakeLLMReviewer(), PACK), bid, res.post.id, post + " "
            )
            now_covered = covered | (numbers_in(unsourced_text) if cite_unsourced else set())
            still = [n for n in dict.fromkeys(NUMBER_RE.findall(post)) if n not in now_covered]
            assert edited.deterministic_compliant is (not still)
            assert edited.status == "draft"


# --------------------------------------------------------------------------------
# C9: a search query never becomes evidence
# --------------------------------------------------------------------------------


# Feature: capture, Property C9: Search queries never become evidence
# Validates: design "Search queries are topics of interest"
@settings(max_examples=100, deadline=None)
@given(
    query=_prose,
    app=st.sampled_from(["Google", "google", " GOOGLE "]),
    bad_ideas=st.lists(_idea, min_size=0, max_size=3),
    post=_prose,
    also_cite_manual=st.booleans(),
)
async def test_c9_search_queries_never_become_evidence(
    session_factory, query, app, bad_ideas, post, also_cite_manual
):
    async with temp_business(session_factory) as (repo, _, bid):
        ideas = FakeIdeaGenerator(bad_ideas, default=IdeaConcept(title="Whatever 2099"))
        origin = CaptureOrigin(
            source_type="extension", origin_app=app,
            sources=(SourceLink("https://www.google.com/search?q=x", "Google search"),),
        )
        out = await submit_capture(_capture_deps(repo, ideas), bid, query, False, origin, now=NOW)
        idea = out.idea
        query_capture = idea.captures[0]

        # The capture is stored as a topic: unverified, and the idea carries no invented number.
        assert query_capture.verified is False
        assert numbers_in(idea.title, idea.summary) <= numbers_in(query, "Google search")
        assert all(kind == "search_query" for kind, _ in ideas.requests)

        claim_ids = [query_capture.id]
        manual_id = None
        if also_cite_manual:
            manual = await repo.add_capture(bid, CaptureInput(content=f"owner note {post}"))
            manual_id = manual.id
            claim_ids.append(manual_id)
        generator = FakeGenerator([canned_post(post, claim_ids)])
        res = await generate_content(
            GenerationDeps(repo, generator, FakeLLMReviewer(), PACK), bid, idea.id, "linkedin"
        )

        # Every claim citing the query is dropped with the stated reason; none is stored.
        assert query_capture.id not in {c.source_capture_id for c in res.post.claims}
        assert [d.reason for d in res.dropped_claims] == [SEARCH_QUERY_REASON]
        assert generator.calls[0].captures[0].verified is False
        if manual_id is None:
            assert res.post.claims == []
            # No claims: any number in the text is uncovered, so the Approve gate stays closed.
            assert res.post.deterministic_compliant is (not NUMBER_RE.search(post))
        else:
            assert [c.source_capture_id for c in res.post.claims] == [manual_id]
