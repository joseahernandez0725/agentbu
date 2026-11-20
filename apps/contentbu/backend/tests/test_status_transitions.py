"""Integration tests for approve_post / mark_posted / reject_idea (real test DB, no network)."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import delete, update

from contentbu.components import FakeGenerator, FakeLLMReviewer
from agentbu.models import Business
from contentbu.models import ContentPost, Idea
from agentbu.repository import BusinessProfileInput, CaptureInput, NotFoundError
from contentbu.repository import IdeaInput, ContentRepository
from contentbu.services import (
    GenerationDeps,
    InvalidTransitionError,
    approve_post,
    generate_content,
    mark_posted,
    reject_idea,
)
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")

IDEA_STATES = ("new", "used", "rejected")
POST_STATES = ("draft", "approved", "posted")


async def _wipe(factory, *business_ids):
    async with factory() as s:
        for bid in business_ids:
            await s.execute(delete(ContentPost).where(ContentPost.business_id == bid))
            await s.execute(delete(Business).where(Business.id == bid))
        await s.commit()


@pytest.fixture
async def env(session_factory):
    async with session_factory() as session:
        repo = ContentRepository(session)
        biz, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Status Co")
        )
        other, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Status Other Co")
        )
        cap = await repo.add_capture(biz.id, CaptureInput(content="Q2 due 15"))
        yield repo, biz.id, other.id, cap.id, session
    await _wipe(session_factory, biz.id, other.id)


async def _idea(env, status="new"):
    repo, bid, _, cap, _ = env
    return await repo.add_idea(
        bid, IdeaInput(title=f"Idea {uuid4()}", capture_ids=(cap,), status=status)
    )


async def _post(env, status="draft"):
    repo, bid, _, cap, session = env
    idea = await _idea(env)
    res = await generate_content(
        GenerationDeps(
            repo, FakeGenerator.with_sources("A post.", [cap]), FakeLLMReviewer(), PACK
        ),
        bid,
        idea.id,
        "x",
    )
    if status != "draft":
        await session.execute(
            update(ContentPost).where(ContentPost.id == res.post.id).values(status=status)
        )
        await session.commit()
    return res.post


# -- valid transitions ------------------------------------------------------


async def test_approve_then_mark_posted(env):
    repo, bid, *_ = env
    post = await _post(env)
    approved = await approve_post(repo, bid, post.id)
    assert approved.status == "approved" and approved.id == post.id
    assert approved.claims  # full ContentPostOut
    posted = await mark_posted(repo, bid, post.id)
    assert posted.status == "posted"
    assert (await repo.get_post(bid, post.id)).status == "posted"


async def test_reject_idea_keeps_it_in_memory_as_rejected(env):
    repo, bid, *_ = env
    idea = await _idea(env)
    out = await reject_idea(repo, bid, idea.id)
    assert out.status == "rejected"
    assert [i.id for i in await repo.list_rejected_ideas(bid)] == [idea.id]
    assert idea.id not in [i.id for i in await repo.list_ideas(bid, status="new")]


# -- invalid transitions ----------------------------------------------------


@pytest.mark.parametrize("start", ["used", "rejected"])
async def test_reject_idea_invalid(env, start):
    repo, bid, *_ = env
    idea = await _idea(env, status=start)
    with pytest.raises(InvalidTransitionError) as ei:
        await reject_idea(repo, bid, idea.id)
    assert ei.value.current_status == start
    assert (await repo.get_idea(bid, idea.id)).status == start


@pytest.mark.parametrize("start", ["approved", "posted"])
async def test_approve_invalid(env, start):
    repo, bid, *_ = env
    post = await _post(env, status=start)
    with pytest.raises(InvalidTransitionError) as ei:
        await approve_post(repo, bid, post.id)
    assert ei.value.current_status == start
    assert (await repo.get_post(bid, post.id)).status == start


async def test_approve_refused_for_non_compliant_post_until_edited(env):
    from contentbu.services import EditDeps, edit_post

    repo, bid, *_ = env
    post = await _post(env)
    # Make the stored draft non-compliant (uncovered number), as generation would.
    await env[4].execute(
        update(ContentPost)
        .where(ContentPost.id == post.id)
        .values(deterministic_compliant=False, non_compliance_reason="uncovered numbers: 99")
    )
    await env[4].commit()
    with pytest.raises(InvalidTransitionError) as ei:
        await approve_post(repo, bid, post.id)
    assert ei.value.current_status == "draft"
    assert "uncovered numbers: 99" in str(ei.value)
    assert (await repo.get_post(bid, post.id)).status == "draft"

    # Editing re-runs the checks; the fixed post can be approved.
    edited = await edit_post(EditDeps(repo, FakeLLMReviewer(), PACK), bid, post.id, "Clean text.")
    assert edited.deterministic_compliant is True
    assert (await approve_post(repo, bid, post.id)).status == "approved"


async def test_approve_ignores_advisory_flags(env):
    repo, bid, _, cap, _ = env
    idea = await _idea(env)
    res = await generate_content(
        GenerationDeps(
            repo,
            FakeGenerator.with_sources("A post.", [cap]),
            FakeLLMReviewer(),
            PACK,
        ),
        bid,
        idea.id,
        "x",
    )
    assert res.post.deterministic_compliant is True
    assert (await approve_post(repo, bid, res.post.id)).status == "approved"


@pytest.mark.parametrize("start", ["draft", "posted"])
async def test_mark_posted_invalid(env, start):
    repo, bid, *_ = env
    post = await _post(env, status=start)
    with pytest.raises(InvalidTransitionError) as ei:
        await mark_posted(repo, bid, post.id)
    assert ei.value.current_status == start
    assert (await repo.get_post(bid, post.id)).status == start


async def test_repo_conditional_transition_rejects_other_pairs(env):
    """Every non-listed (from, to) pair is refused by the services' table."""
    from contentbu.services.status import IDEA_TRANSITIONS, POST_TRANSITIONS

    assert {(a, b) for a in IDEA_STATES for b in IDEA_STATES} - IDEA_TRANSITIONS >= {
        ("used", "new"),
        ("rejected", "new"),
        ("used", "rejected"),
        ("new", "new"),
        ("rejected", "used"),
    }
    assert {(a, b) for a in POST_STATES for b in POST_STATES} - POST_TRANSITIONS >= {
        ("posted", "draft"),
        ("posted", "approved"),
        ("draft", "posted"),
        ("approved", "approved"),
    }


# -- isolation --------------------------------------------------------------


async def test_foreign_or_missing_ids_not_found_and_unchanged(env):
    repo, bid, other, *_ = env
    post = await _post(env)
    idea = await _idea(env)
    for call, eid in (
        (approve_post, post.id),
        (mark_posted, post.id),
        (reject_idea, idea.id),
    ):
        with pytest.raises(NotFoundError):
            await call(repo, other, eid)
        with pytest.raises(NotFoundError):
            await call(repo, bid, uuid4())
    assert (await repo.get_post(bid, post.id)).status == "draft"
    assert (await repo.get_idea(bid, idea.id)).status == "new"


# -- concurrency ------------------------------------------------------------


async def test_concurrent_double_approve_single_success(env, session_factory):
    _, bid, *_ = env
    post = await _post(env)

    async def attempt():
        async with session_factory() as s:
            return await approve_post(ContentRepository(s), bid, post.id)

    results = await asyncio.gather(attempt(), attempt(), return_exceptions=True)
    ok = [r for r in results if not isinstance(r, Exception)]
    bad = [r for r in results if isinstance(r, InvalidTransitionError)]
    assert len(ok) == 1 and len(bad) == 1
    assert bad[0].current_status == "approved"


async def test_concurrent_double_reject_single_success(env, session_factory):
    _, bid, *_ = env
    idea = await _idea(env)

    async def attempt():
        async with session_factory() as s:
            return await reject_idea(ContentRepository(s), bid, idea.id)

    results = await asyncio.gather(attempt(), attempt(), return_exceptions=True)
    assert sum(not isinstance(r, Exception) for r in results) == 1
    assert sum(isinstance(r, InvalidTransitionError) for r in results) == 1
