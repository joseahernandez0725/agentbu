"""Integration tests for edit_post (fakes only, real test DB, no network)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import delete, update

from contentbu.components import FakeGenerator, FakeLLMReviewer
from agentbu.components.nebius import NebiusAPIError, NebiusTimeoutError
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput, NotFoundError
from contentbu.repository import IdeaInput, ContentRepository
from contentbu.services import (
    EditDeps,
    EmptyPostTextError,
    GenerationDeps,
    InvalidTransitionError,
    edit_post,
    generate_content,
)
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")


async def _wipe(session, business_id):
    await session.execute(delete(ContentPost).where(ContentPost.business_id == business_id))
    await session.execute(delete(Business).where(Business.id == business_id))
    await session.commit()


@pytest.fixture
async def env(session_factory):
    """A business with one generated draft post (network x, flagged 'orig')."""
    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Edit Co")
        )
        cap = await repo.add_capture(business.id, CaptureInput(content="Q2 due 15"))
        idea = await repo.add_idea(
            business.id, IdeaInput(title="Quarterly taxes", capture_ids=(cap.id,))
        )
        gen = FakeGenerator.with_sources("Original post.", [cap.id])
        reviewer = FakeLLMReviewer.flag_every_post(rule="orig", reason="orig reason")
        res = await generate_content(
            GenerationDeps(repo, gen, reviewer, PACK), business.id, idea.id, "x"
        )
        yield repo, business.id, cap.id, idea.id, res.post, session
    async with session_factory() as cleanup:
        await _wipe(cleanup, business.id)
        await cleanup.commit()


def _deps(repo, reviewer=None, re_review=True):
    return EditDeps(repo, reviewer or FakeLLMReviewer(), PACK, re_review=re_review)


async def _set_status(session, post_id, status):
    await session.execute(
        update(ContentPost).where(ContentPost.id == post_id).values(status=status)
    )
    await session.commit()


async def test_edit_draft_stays_draft(env):
    repo, bid, _, _, post, _ = env
    out = await edit_post(_deps(repo), bid, post.id, "Better post.")
    assert out.status == "draft" and out.post_text == "Better post."
    assert [c.id for c in out.claims] == [c.id for c in post.claims]


async def test_edit_approved_reverts_to_draft(env):
    repo, bid, _, _, post, session = env
    await _set_status(session, post.id, "approved")
    out = await edit_post(_deps(repo), bid, post.id, "Changed after approval.")
    assert out.status == "draft"
    assert (await repo.get_post(bid, post.id)).status == "draft"


async def test_owner_edit_stored(env):
    repo, bid, _, _, post, _ = env
    await edit_post(_deps(repo), bid, post.id, "Better post.")
    edits = await repo.list_owner_edits(bid, post.id)
    assert [(e.previous_text, e.new_text) for e in edits] == [
        ("Original post.", "Better post.")
    ]


async def test_compliance_recomputed(env):
    repo, bid, _, _, post, _ = env
    assert post.deterministic_compliant is True
    too_long = await edit_post(_deps(repo), bid, post.id, "a" * 300)
    assert too_long.deterministic_compliant is False
    assert "length_limit" in too_long.non_compliance_reason
    fixed = await edit_post(_deps(repo), bid, post.id, "Short again.")
    assert fixed.deterministic_compliant is True
    assert fixed.non_compliance_reason is None


async def test_flags_replaced_by_re_review(env):
    repo, bid, _, _, post, _ = env
    assert [f.rule for f in post.advisory_flags] == ["orig"]
    reviewer = FakeLLMReviewer.flag_every_post(rule="new", reason="new reason")
    out = await edit_post(_deps(repo, reviewer), bid, post.id, "Edited.")
    assert [(f.rule, f.reason) for f in out.advisory_flags] == [("new", "new reason")]
    assert reviewer.calls[0][0] == "Edited."

    clean = await edit_post(_deps(repo, FakeLLMReviewer()), bid, post.id, "Edited 2.")
    assert clean.advisory_flags == []


async def test_flags_untouched_without_re_review(env):
    repo, bid, _, _, post, _ = env
    reviewer = FakeLLMReviewer.flag_every_post(rule="new")
    out = await edit_post(_deps(repo, reviewer, re_review=False), bid, post.id, "Edited.")
    assert reviewer.call_count == 0
    assert [f.rule for f in out.advisory_flags] == ["orig"]
    assert out.post_text == "Edited."


@pytest.mark.parametrize("err", [NebiusTimeoutError, NebiusAPIError])
async def test_reviewer_error_changes_nothing(env, err):
    repo, bid, _, _, post, session = env
    await _set_status(session, post.id, "approved")
    with pytest.raises(err):
        await edit_post(_deps(repo, FakeLLMReviewer([err()])), bid, post.id, "a" * 300)
    after = await repo.get_post(bid, post.id)
    assert after.post_text == "Original post."
    assert after.status == "approved"
    assert after.deterministic_compliant is True
    assert [f.rule for f in after.advisory_flags] == ["orig"]
    assert await repo.list_owner_edits(bid) == []


async def test_foreign_business_not_found(env):
    repo, bid, _, _, post, session = env
    other, _, _ = await repo.upsert_business_profile(
        "professional-services", BusinessProfileInput(name="Other Edit Co")
    )
    try:
        with pytest.raises(NotFoundError):
            await edit_post(_deps(repo), other.id, post.id, "Hijack.")
        with pytest.raises(NotFoundError):
            await edit_post(_deps(repo), bid, uuid4(), "Nothing.")
        assert (await repo.get_post(bid, post.id)).post_text == "Original post."
    finally:
        await _wipe(session, other.id)


async def test_posted_post_rejected(env):
    repo, bid, _, _, post, session = env
    await _set_status(session, post.id, "posted")
    reviewer = FakeLLMReviewer()
    with pytest.raises(InvalidTransitionError):
        await edit_post(_deps(repo, reviewer), bid, post.id, "Too late.")
    after = await repo.get_post(bid, post.id)
    assert after.post_text == "Original post." and after.status == "posted"
    assert reviewer.call_count == 0
    assert await repo.list_owner_edits(bid) == []


@pytest.mark.parametrize("text", ["", "   ", "\n\t "])
async def test_blank_text_rejected(env, text):
    repo, bid, _, _, post, _ = env
    with pytest.raises(EmptyPostTextError):
        await edit_post(_deps(repo), bid, post.id, text)
    assert (await repo.get_post(bid, post.id)).post_text == "Original post."
    assert await repo.list_owner_edits(bid) == []


async def test_identical_text_is_noop(env):
    repo, bid, _, _, post, session = env
    await _set_status(session, post.id, "approved")
    reviewer = FakeLLMReviewer()
    out = await edit_post(_deps(repo, reviewer), bid, post.id, "Original post.")
    assert out.post_text == "Original post."
    assert out.status == "approved"  # nothing changed
    assert await repo.list_owner_edits(bid) == []
    assert reviewer.call_count == 0


async def test_next_generation_sees_the_edit(env):
    repo, bid, cap, _, post, _ = env
    second = await repo.add_idea(bid, IdeaInput(title="Another", capture_ids=(cap,)))
    third = await repo.add_idea(bid, IdeaInput(title="Third", capture_ids=(cap,)))
    gen = FakeGenerator.with_sources("Next post.", [cap])
    deps = GenerationDeps(repo, gen, FakeLLMReviewer(), PACK)

    await generate_content(deps, bid, second.id, "linkedin")
    await edit_post(_deps(repo), bid, post.id, "Owner rewrote this.")
    await generate_content(deps, bid, third.id, "linkedin")

    first_edits = [(e.previous_text, e.new_text) for e in gen.calls[0].memory.owner_edits]
    second_edits = [(e.previous_text, e.new_text) for e in gen.calls[1].memory.owner_edits]
    assert first_edits == []
    assert second_edits == [("Original post.", "Owner rewrote this.")]
