"""Property test: memory is isolated per business (no cross-business leakage).

Moved from the base's suite with the idea and post methods (lean-base spec); the property is the same.

Drives the real ``ContentRepository`` against the test Postgres with generated
data for two businesses, then checks that every scoped query returns exactly
that business's rows and none of the other's.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import delete

from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import CaptureInput, NebiusLogInput, NotFoundError
from contentbu.repository import AdvisoryFlagInput, ClaimInput, ContentRepository, IdeaInput, PostInput

pytestmark = pytest.mark.integration

_text = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
    min_size=1,
    max_size=40,
)


@dataclass(frozen=True)
class PostSpec:
    text: str
    network: str
    claim_picks: tuple[int, ...]  # indexes into the business's captures
    flag_reason: str | None
    edits: tuple[str, ...]


@dataclass(frozen=True)
class IdeaSpec:
    title: str
    capture_picks: tuple[int, ...]
    status: str
    post: PostSpec | None


@dataclass(frozen=True)
class BusinessSpec:
    captures: tuple[str, ...]
    ideas: tuple[IdeaSpec, ...]
    logs: tuple[int, ...]  # input_tokens of each Nebius log


_post = st.builds(
    PostSpec,
    text=_text,
    network=st.sampled_from(["linkedin", "x", "instagram", "facebook"]),
    claim_picks=st.lists(st.integers(0, 2), max_size=3).map(tuple),
    flag_reason=st.none() | _text,
    edits=st.lists(_text, max_size=2).map(tuple),
)
_idea = st.builds(
    IdeaSpec,
    title=_text,
    capture_picks=st.lists(st.integers(0, 2), max_size=3).map(tuple),
    status=st.sampled_from(["new", "used", "rejected"]),
    post=st.none() | _post,
)
_business = st.builds(
    BusinessSpec,
    captures=st.lists(_text, min_size=1, max_size=3).map(tuple),
    ideas=st.lists(_idea, max_size=3).map(tuple),
    logs=st.lists(st.integers(0, 10_000), max_size=3).map(tuple),
)


@dataclass
class Populated:
    business_id: UUID
    capture_ids: set[UUID]
    idea_ids: set[UUID]
    post_ids: set[UUID]
    edit_ids: set[UUID]
    log_ids: set[UUID]


async def _populate(repo: ContentRepository, bid: UUID, spec: BusinessSpec) -> Populated:
    caps = [
        (await repo.add_capture(bid, CaptureInput(content=c))).id
        for c in spec.captures
    ]
    out = Populated(bid, set(caps), set(), set(), set(), set())
    for idea_spec in spec.ideas:
        picks = {caps[i % len(caps)] for i in idea_spec.capture_picks}
        idea = await repo.add_idea(
            bid,
            IdeaInput(title=idea_spec.title, capture_ids=tuple(picks)),
        )
        idea_id = idea.id
        out.idea_ids.add(idea_id)
        if idea_spec.post is not None:
            p = idea_spec.post
            post = await repo.save_post(
                bid,
                PostInput(
                    idea_id=idea_id,
                    post_text=p.text,
                    network=p.network,
                    deterministic_compliant=True,
                    claims=tuple(
                        ClaimInput(p.text, caps[i % len(caps)]) for i in p.claim_picks
                    ),
                    advisory_flags=(
                        (AdvisoryFlagInput("rule", p.flag_reason),)
                        if p.flag_reason
                        else ()
                    ),
                ),
                mark_idea_used=True,
            )
            post_id = post.id
            out.post_ids.add(post_id)
            prev = p.text
            for new in p.edits:
                edit = await repo.add_owner_edit(bid, post_id, prev, new)
                out.edit_ids.add(edit.id)
                prev = new
        if idea_spec.status != "new" and idea_spec.post is None:
            await repo.update_idea_status(bid, idea_id, idea_spec.status)
    for tokens in spec.logs:
        await repo.log_nebius_call(
            bid, NebiusLogInput("m", tokens, 1, Decimal("0.0001"), 5, "generation")
        )
    out.log_ids = {l.id for l in await repo.list_nebius_logs(bid)}
    return out


async def _snapshot(repo: ContentRepository, bid: UUID) -> dict[str, set[UUID]]:
    return {
        "captures": {c.id for c in await repo.list_captures(bid)},
        "ideas": {i.id for i in await repo.list_ideas(bid)},
        "edits": {e.id for e in await repo.list_owner_edits(bid)},
        "logs": {l.id for l in await repo.list_nebius_logs(bid)},
    }


# Feature: skeleton-core, Property 4: Memory Isolation
# Validates: Requirements 1.3, 2.4, 4.3, 6.3, 16.2
@settings(max_examples=100, deadline=None)
@given(spec_a=_business, spec_b=_business)
async def test_memory_isolation_no_cross_business_leakage(
    session_factory, spec_a, spec_b
):
    async with session_factory() as setup:
        biz_a = Business(style_pack="professional-services")
        biz_b = Business(style_pack="construction")
        setup.add_all([biz_a, biz_b])
        await setup.commit()
        a_id, b_id = biz_a.id, biz_b.id

    try:
        async with session_factory() as session:
            repo = ContentRepository(session)
            a = await _populate(repo, a_id, spec_a)
            b = await _populate(repo, b_id, spec_b)

            for mine, theirs in ((a, b), (b, a)):
                snap = await _snapshot(repo, mine.business_id)
                # Exactly my rows, none of theirs, for every data model.
                assert snap["captures"] == mine.capture_ids
                assert snap["ideas"] == mine.idea_ids
                assert snap["edits"] == mine.edit_ids
                assert snap["logs"] == mine.log_ids
                assert await repo.get_capture_ids(mine.business_id) == mine.capture_ids
                assert not snap["captures"] & theirs.capture_ids
                assert not snap["ideas"] & theirs.idea_ids
                assert not snap["edits"] & theirs.edit_ids
                assert not snap["logs"] & theirs.log_ids
                # Rejected-ideas view is scoped too.
                rejected = {
                    i.id for i in await repo.list_rejected_ideas(mine.business_id)
                }
                assert rejected <= mine.idea_ids

                # Lookups of the other business's ids behave like "not found".
                for idea_id in theirs.idea_ids:
                    with pytest.raises(NotFoundError):
                        await repo.update_idea_status(
                            mine.business_id, idea_id, "rejected"
                    )
                for post_id in theirs.post_ids:
                    with pytest.raises(NotFoundError):
                        await repo.add_owner_edit(
                            mine.business_id, post_id, "x", "y"
                        )
                    assert not await repo.list_owner_edits(
                        mine.business_id, post_id
                    )
                # Foreign ideas / captures cannot back a post or an idea.
                for idea_id in theirs.idea_ids:
                    with pytest.raises(NotFoundError):
                        await repo.save_post(
                            mine.business_id,
                            PostInput(idea_id, "t", "x", True),
                        )
                for cap_id in list(theirs.capture_ids)[:1]:
                    with pytest.raises(NotFoundError):
                        await repo.add_idea(
                            mine.business_id,
                            IdeaInput("c", capture_ids=(cap_id,)),
                        )
    finally:
        # Independent examples: claims -> captures has no cascade, so remove
        # posts (and their claims) before the businesses cascade the rest.
        async with session_factory() as cleanup:
            await cleanup.execute(
                delete(ContentPost).where(ContentPost.business_id.in_([a_id, b_id]))
            )
            await cleanup.execute(delete(Business).where(Business.id.in_([a_id, b_id])))
            await cleanup.commit()
