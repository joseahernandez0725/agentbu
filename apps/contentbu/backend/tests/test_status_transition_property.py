"""Property test: Idea and Content_Post status changes follow their state machines.

Random operation sequences run through the real services against the real test
Postgres (fakes for the generator and reviewer, no network). An independent
model, written here and separate from the services' transition tables, predicts
for every operation whether it must succeed and the resulting status. After each
operation the status is re-read from the DB.
"""

from __future__ import annotations

from itertools import count

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError

from contentbu.components import FakeGenerator, FakeLLMReviewer
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import IdeaInput, ContentRepository
from contentbu.services import (
    EditDeps,
    GenerationDeps,
    InvalidTransitionError,
    approve_post,
    edit_post,
    generate_content,
    mark_posted,
    reject_idea,
)
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")

# -- independent model --------------------------------------------------------
# op -> {current status: resulting status}; an absent current status means the op
# must be refused with InvalidTransitionError and leave the status unchanged.
IDEA_MODEL = {
    "reject": {"new": "rejected"},
    "generate": {"new": "used"},
}
POST_MODEL = {
    "approve": {"draft": "approved"},
    "mark_posted": {"approved": "posted"},
    # edit: draft stays draft (allowed), approved reverts to draft, posted refused
    "edit": {"draft": "draft", "approved": "draft"},
    # edit_bad: same transitions, but leaves the post non-compliant
    "edit_bad": {"draft": "draft", "approved": "draft"},
}

_texts = count()


def _letters(n: int) -> str:
    """Digit-free unique token (digits would trip the sourced-number check)."""
    return "".join(chr(97 + int(d)) for d in str(n))


async def _cleanup(session_factory, business_id):
    async with session_factory() as c:
        await c.execute(delete(ContentPost).where(ContentPost.business_id == business_id))
        await c.execute(delete(Business).where(Business.id == business_id))
        await c.commit()


async def _generate(repo, business_id, idea_id, cap_id):
    deps = GenerationDeps(
        repo, FakeGenerator.with_sources("A post.", [cap_id]), FakeLLMReviewer(), PACK
    )
    return await generate_content(deps, business_id, idea_id, "x")


async def _new_idea(repo, business_id, cap_id):
    return await repo.add_idea(
        business_id, IdeaInput(title=f"Idea {next(_texts)}", capture_ids=(cap_id,))
    )


# Feature: skeleton-core, Property 6: Status Transition Validity
# Validates: Requirements 11.1, 11.2, 11.3, 11.4, 11.5, 11.6, 11.7, 11.8, 11.9, 14.1, 14.4
@settings(max_examples=100, deadline=None)
@given(
    idea_ops=st.lists(st.sampled_from(sorted(IDEA_MODEL)), min_size=1, max_size=6),
    post_ops=st.lists(st.sampled_from(sorted(POST_MODEL)), min_size=1, max_size=10),
)
async def test_status_transitions_follow_state_machines(session_factory, idea_ops, post_ops):
    async with session_factory() as s:
        biz, _, _ = await ContentRepository(s).upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Transition Co")
        )
        business_id = biz.id
    try:
        async with session_factory() as session:
            repo = ContentRepository(session)
            cap = (await repo.add_capture(business_id, CaptureInput(content="Q2 due 15"))).id

            # -- ideas -----------------------------------------------------------
            # Req 11.2: a new idea starts as 'new'.
            idea = await _new_idea(repo, business_id, cap)
            assert idea.status == "new"

            # Companions reached through legitimate flows.
            companion_new = await _new_idea(repo, business_id, cap)
            companion_rej = await _new_idea(repo, business_id, cap)
            await reject_idea(repo, business_id, companion_rej.id)
            companion_used = await _new_idea(repo, business_id, cap)
            first = await _generate(repo, business_id, companion_used.id, cap)
            # Req 11.3: generation yields a draft post and a used idea.
            assert first.post.status == "draft"
            assert (await repo.get_idea(business_id, companion_used.id)).status == "used"
            companions = {
                companion_new.id: "new",
                companion_rej.id: "rejected",
                companion_used.id: "used",
            }

            model_status = "new"
            for op in idea_ops:
                expected = IDEA_MODEL[op].get(model_status)
                try:
                    if op == "reject":
                        out = await reject_idea(repo, business_id, idea.id)
                    else:
                        out = (await _generate(repo, business_id, idea.id, cap)).post
                    raised = None
                except InvalidTransitionError as exc:
                    out, raised = None, exc
                if expected is None:
                    assert raised is not None, f"{op} from {model_status} must be refused"
                    assert raised.current_status == model_status
                else:
                    assert raised is None, f"{op} from {model_status} must succeed"
                    if op == "generate":
                        assert out.status == "draft"
                    else:
                        assert out.status == expected
                    model_status = expected
                # Status re-read from the DB equals the model.
                assert (await repo.get_idea(business_id, idea.id)).status == model_status

                # Req 14.4: the board (status='new') holds only 'new' ideas.
                board = await repo.list_ideas(business_id, status="new")
                assert all(i.status == "new" for i in board)
                board_ids = {i.id for i in board}
                assert (idea.id in board_ids) == (model_status == "new")
                assert (companion_new.id in board_ids) is True
                assert companion_rej.id not in board_ids
                assert companion_used.id not in board_ids
                rejected_ids = {i.id for i in await repo.list_rejected_ideas(business_id)}
                assert (idea.id in rejected_ids) == (model_status == "rejected")
                assert companion_rej.id in rejected_ids
                for cid, st_ in companions.items():
                    assert (await repo.get_idea(business_id, cid)).status == st_

            # -- posts -----------------------------------------------------------
            post = first.post
            model_status = "draft"
            model_compliant = True  # the generated "A post." has no numbers
            for op in post_ops:
                expected = POST_MODEL[op].get(model_status)
                # Deterministic violations block approval (draft -> approved only
                # when compliant); edits re-run the checks on the new text.
                if op == "approve" and expected is not None and not model_compliant:
                    expected = None
                try:
                    if op == "approve":
                        await approve_post(repo, business_id, post.id)
                    elif op == "mark_posted":
                        await mark_posted(repo, business_id, post.id)
                    else:
                        deps = EditDeps(repo, FakeLLMReviewer(), PACK)
                        n = _letters(next(_texts))
                        # "edit_bad" embeds a number no claim covers -> non-compliant.
                        new_text = f"Edited {n}." if op == "edit" else f"Edited {n} 4242."
                        await edit_post(deps, business_id, post.id, new_text)
                        model_compliant = op == "edit"
                    raised = None
                except InvalidTransitionError as exc:
                    raised = exc
                if expected is None:
                    assert raised is not None, f"{op} from {model_status} must be refused"
                    assert raised.current_status == model_status
                    if op == "approve" and model_status == "draft":
                        assert "4242" in str(raised)  # carries the non-compliance reason
                else:
                    assert raised is None, f"{op} from {model_status} must succeed"
                    model_status = expected
                stored = await repo.get_post(business_id, post.id)
                assert stored.status == model_status
                assert stored.deterministic_compliant == model_compliant
    finally:
        await _cleanup(session_factory, business_id)


async def test_check_constraint_rejects_invalid_status(session_factory):
    """Schema backstop: raw UPDATEs to an unknown status violate the CHECK constraint."""
    async with session_factory() as s:
        biz, _, _ = await ContentRepository(s).upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Check Co")
        )
        business_id = biz.id
    try:
        async with session_factory() as session:
            repo = ContentRepository(session)
            cap = (await repo.add_capture(business_id, CaptureInput(content="x"))).id
            idea = await _new_idea(repo, business_id, cap)
            post = (await _generate(repo, business_id, (await _new_idea(repo, business_id, cap)).id, cap)).post
            for table, row_id in (("ideas", idea.id), ("content_posts", post.id)):
                with pytest.raises(IntegrityError):
                    await session.execute(
                        text(f"UPDATE {table} SET status = 'bogus' WHERE id = :i"), {"i": row_id}
                    )
                await session.rollback()
    finally:
        await _cleanup(session_factory, business_id)
