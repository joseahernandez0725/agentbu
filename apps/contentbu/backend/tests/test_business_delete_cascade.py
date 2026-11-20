"""How a business with posts is deleted (lean-base spec, task 15: the risk of the base's ``business_support.py``).

The schema that ``0001`` to ``0007`` built (unchanged by this spec): ``claims.source_capture_id`` points at ``captures`` with no
``ON DELETE`` (NO ACTION), while ``captures`` and ``content_posts`` cascade from ``businesses``. Measured on PostgreSQL:

* one ``DELETE`` of a business whose post has a claim **fails** with ``fk_claims_source_capture_id_captures``: the cascade to
  ``captures`` is checked before the claims are gone;
* deleting the business's posts first (their claims, flags and edits cascade), then the business, removes everything.

So whoever creates posts deletes them first. The base's helper (``business_support.py``) no longer does: after the move the base
cannot create a post, so its tests never leave one, and one ``DELETE`` of the business is enough there. ContentBu's helpers and
fixtures keep deleting posts first, as they always did.
"""
from __future__ import annotations

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from agentbu.models import Business, Capture
from contentbu.models import (
    AdvisoryFlag,
    Claim,
    ContentPost,
    Idea,
    IdeaCapture,
    OwnerEdit,
)
from agentbu.repository import CaptureInput
from contentbu.repository import AdvisoryFlagInput, ClaimInput, ContentRepository, IdeaInput, PostInput

pytestmark = pytest.mark.integration


async def _business_with_a_post(session_factory):
    async with session_factory() as s:
        business = Business(style_pack="professional-services")
        s.add(business)
        await s.commit()
        bid = business.id
    async with session_factory() as s:
        repo = ContentRepository(s)
        cited = await repo.add_capture(bid, CaptureInput(content="fact 42"))
        pictured = await repo.add_capture(bid, CaptureInput(content="the job"))
        idea = await repo.add_idea(bid, IdeaInput(title="t", capture_ids=(cited.id, pictured.id)))
        post = await repo.save_post(
            bid,
            PostInput(
                idea_id=idea.id,
                post_text="42",
                network="x",
                deterministic_compliant=True,
                claims=(ClaimInput("42", cited.id),),
                advisory_flags=(AdvisoryFlagInput("r", "why"),),
                photo_capture_id=pictured.id,
            ),
            mark_idea_used=True,
        )
        await repo.add_owner_edit(bid, post.id, "42", "43")
        return bid, idea.id, post.id, (cited.id, pictured.id)


async def test_one_delete_of_a_business_with_a_claim_is_refused_and_changes_nothing(session_factory):
    bid, idea_id, post_id, _ = await _business_with_a_post(session_factory)
    try:
        async with session_factory() as s:
            with pytest.raises(IntegrityError, match="fk_claims_source_capture_id_captures"):
                await s.execute(delete(Business).where(Business.id == bid))
            await s.rollback()
        async with session_factory() as s:
            assert await s.scalar(select(func.count()).select_from(ContentPost).where(ContentPost.id == post_id)) == 1
    finally:
        async with session_factory() as s:
            await s.execute(delete(ContentPost).where(ContentPost.business_id == bid))
            await s.execute(delete(Business).where(Business.id == bid))
            await s.commit()


async def test_posts_first_then_the_business_removes_everything_it_owns(session_factory):
    bid, idea_id, post_id, capture_ids = await _business_with_a_post(session_factory)
    async with session_factory() as s:
        await s.execute(delete(ContentPost).where(ContentPost.business_id == bid))
        await s.execute(delete(Business).where(Business.id == bid))
        await s.commit()

    async with session_factory() as s:
        counts = {
            "ideas": await s.scalar(select(func.count()).select_from(Idea).where(Idea.id == idea_id)),
            "idea_captures": await s.scalar(
                select(func.count()).select_from(IdeaCapture).where(IdeaCapture.idea_id == idea_id)
            ),
            "content_posts": await s.scalar(select(func.count()).select_from(ContentPost).where(ContentPost.id == post_id)),
            "claims": await s.scalar(select(func.count()).select_from(Claim).where(Claim.content_post_id == post_id)),
            "advisory_flags": await s.scalar(
                select(func.count()).select_from(AdvisoryFlag).where(AdvisoryFlag.content_post_id == post_id)
            ),
            "owner_edits": await s.scalar(
                select(func.count()).select_from(OwnerEdit).where(OwnerEdit.content_post_id == post_id)
            ),
            "captures": await s.scalar(select(func.count()).select_from(Capture).where(Capture.id.in_(capture_ids))),
        }
    assert counts == dict.fromkeys(counts, 0)
