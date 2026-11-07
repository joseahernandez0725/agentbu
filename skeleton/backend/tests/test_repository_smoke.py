"""Smoke tests for MemoryRepository: business scoping and atomic save_post."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from contentbu.models import Business, ContentPost
from contentbu.repository import (
    AdvisoryFlagInput,
    CaptureInput,
    ClaimInput,
    IdeaInput,
    MemoryRepository,
    NebiusLogInput,
    NotFoundError,
    PersonalCaptureError,
    PostInput,
)

pytestmark = pytest.mark.integration


@pytest.fixture
async def businesses(session_factory):
    async with session_factory() as s:
        a, b = Business(style_pack="professional-services"), Business(
            style_pack="professional-services"
        )
        s.add_all([a, b])
        await s.commit()
        ids = (a.id, b.id)
    yield ids
    async with session_factory() as s:
        # claims -> captures has no cascade, so drop posts (and claims) first
        await s.execute(delete(ContentPost).where(ContentPost.business_id.in_(ids)))
        await s.execute(delete(Business).where(Business.id.in_(ids)))
        await s.commit()


@pytest.fixture
async def repo(session_factory):
    async with session_factory() as s:
        yield MemoryRepository(s)


async def test_captures_and_ideas_are_business_scoped(repo, businesses):
    a, b = businesses
    cap = await repo.add_capture(a, CaptureInput(content="quarterly taxes"))
    idea = await repo.add_idea(a, IdeaInput(concept="c", capture_ids=(cap.id,)))
    cap_id, idea_id = cap.id, idea.id  # a rollback expires ORM instances

    assert await repo.get_capture_ids(a) == {cap_id}
    assert await repo.get_capture_ids(b) == set()
    assert await repo.list_captures(b) == []
    assert await repo.list_ideas(b) == []
    assert [i.id for i in await repo.list_ideas(a, status="new")] == [idea_id]
    assert await repo.list_ideas(a, status="used") == []

    with pytest.raises(NotFoundError):
        await repo.update_idea_status(b, idea_id, "rejected")
    with pytest.raises(NotFoundError):  # foreign capture cannot back an idea
        await repo.add_idea(b, IdeaInput(concept="x", capture_ids=(cap_id,)))

    await repo.update_idea_status(a, idea_id, "rejected")
    assert [i.id for i in await repo.list_rejected_ideas(a)] == [idea_id]
    assert await repo.list_rejected_ideas(b) == []


async def test_personal_capture_never_persisted_and_counter(repo, businesses):
    a, b = businesses
    with pytest.raises(PersonalCaptureError):
        await repo.add_capture(
            a, CaptureInput(content="my vacation", classification="personal")
        )
    assert await repo.list_captures(a) == []
    assert await repo.increment_discarded(a) == 1
    assert await repo.increment_discarded(a) == 2
    assert await repo.increment_discarded(b) == 1


async def test_edits_and_logs_scoped_and_post_lookup_isolated(repo, businesses):
    a, b = businesses
    cap = await repo.add_capture(a, CaptureInput(content="fact 42"))
    idea = await repo.add_idea(a, IdeaInput(concept="c", capture_ids=(cap.id,)))
    post = await repo.save_post(
        a,
        PostInput(
            idea_id=idea.id, post_text="t", network="x", deterministic_compliant=True
        ),
    )
    post_id = post.id
    with pytest.raises(NotFoundError):
        await repo.add_owner_edit(b, post_id, "t", "t2")
    await repo.add_owner_edit(a, post_id, "t", "t2")
    assert len(await repo.list_owner_edits(a, post_id)) == 1
    assert await repo.list_owner_edits(b) == []

    await repo.log_nebius_call(
        a, NebiusLogInput("m", 1, 2, Decimal("0.0001"), 10, "generation")
    )
    assert len(await repo.list_nebius_logs(a)) == 1
    assert await repo.list_nebius_logs(b) == []


async def test_save_post_atomic_success(repo, businesses):
    a, _ = businesses
    cap = await repo.add_capture(a, CaptureInput(content="fact 42"))
    idea = await repo.add_idea(a, IdeaInput(concept="c", capture_ids=(cap.id,)))
    post = await repo.save_post(
        a,
        PostInput(
            idea_id=idea.id,
            post_text="42 is a fact",
            network="linkedin",
            deterministic_compliant=True,
            claims=(ClaimInput("fact 42", cap.id),),
            advisory_flags=(AdvisoryFlagInput("r", "why"),),
        ),
        mark_idea_used=True,
    )
    assert post.status == "draft"
    assert [c.source_capture_id for c in post.claims] == [cap.id]
    assert [f.rule for f in post.advisory_flags] == ["r"]
    assert [i.status for i in await repo.list_ideas(a)] == ["used"]


async def test_save_post_rolls_back_everything_on_failure(
    repo, session_factory, businesses
):
    a, b = businesses
    cap_a = await repo.add_capture(a, CaptureInput(content="mine"))
    cap_b = await repo.add_capture(b, CaptureInput(content="theirs"))
    idea = await repo.add_idea(a, IdeaInput(concept="c", capture_ids=(cap_a.id,)))
    cap_b_id, idea_id = cap_b.id, idea.id  # a rollback expires ORM instances

    # Claim sourced from another business's capture -> whole save is rejected.
    with pytest.raises(NotFoundError):
        await repo.save_post(
            a,
            PostInput(
                idea_id=idea_id,
                post_text="t",
                network="x",
                deterministic_compliant=True,
                claims=(ClaimInput("x", cap_b_id),),
            ),
            mark_idea_used=True,
        )
    # Unknown capture id hits the same guard; idea of another business too.
    with pytest.raises(NotFoundError):
        await repo.save_post(
            b,
            PostInput(
                idea_id=idea_id,
                post_text="t",
                network="x",
                deterministic_compliant=True,
            ),
            mark_idea_used=True,
        )
    with pytest.raises(NotFoundError):
        await repo.save_post(
            a,
            PostInput(
                idea_id=idea_id,
                post_text="t",
                network="x",
                deterministic_compliant=True,
                claims=(ClaimInput("x", uuid4()),),
            ),
        )

    async with session_factory() as s:
        assert (
            await s.scalars(select(ContentPost).where(ContentPost.business_id.in_(businesses)))
        ).all() == []
    assert [i.status for i in await repo.list_ideas(a)] == ["new"]
