"""Property test: stored memory shapes generation (voice samples, owner edits, rejected ideas).

Runs ``generate_content`` against the real test Postgres. Memory comes from the
real repository; a second business is seeded with its own memory and must
never leak. Layer 1 spies on the payload with ``FakeGenerator``; layer 2 renders
the pack's real generation prompt through ``NebiusGenerator`` wired to a
``FakeNebiusClient`` (no network).
"""

from __future__ import annotations

from collections import Counter
from uuid import uuid4

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import delete

from contentbu.components import FakeGenerator, FakeLLMReviewer, FakeNebiusClient, NebiusGenerator
from agentbu.config import Settings
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import IdeaInput, ContentRepository, PostInput
from contentbu.schemas import RawPost
from contentbu.services import GenerationDeps, generate_content
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")

# Unicode/Spanish-heavy text; no NUL, surrogates, control chars or line separators.
_ALPHABET = st.one_of(
    st.characters(
        blacklist_categories=("Cs", "Cc", "Zl", "Zp"), blacklist_characters=("\x00",)
    ),
    st.sampled_from(list("áéíóúñÑ¿¡üÜ")),
)
_text = st.text(_ALPHABET, min_size=1, max_size=40)
# Small pool so duplicates are common.
_dup_text = st.sampled_from(["Hola, claro y directo", "Plain and direct.", "¿Qué tal?", "año fiscal"])
_memory_text = st.one_of(_text, _dup_text)

_edit = st.tuples(_memory_text, _memory_text)
_scenario = st.fixed_dictionaries(
    {
        "voice": st.lists(_memory_text, max_size=6),
        "edits": st.lists(_edit, max_size=6),
        "rejected": st.lists(_memory_text, max_size=6),
        # Non-rejected ideas that must stay out of rejected_ideas.
        "other_ideas": st.lists(
            st.tuples(_memory_text, st.sampled_from(["new", "used"])), max_size=3
        ),
        "network": st.sampled_from(["linkedin", "x"]),
        "n_foreign": st.integers(1, 3),
    }
)


async def _seed(session_factory, sc):
    """Seed business A (with scenario memory) and B (marked foreign memory)."""
    marker = f"⟦OTHER-{uuid4()}⟧"
    async with session_factory() as s:
        repo = ContentRepository(s)
        a, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(name="Ctx Co", voice_samples=tuple(sc["voice"])),
        )
        b, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(
                name="Other Ctx Co",
                voice_samples=tuple(f"{marker} voice {i}" for i in range(sc["n_foreign"])),
            ),
        )
        ids = (a.id, b.id)
    return marker, ids


async def _add_post(repo, business_id, tag):
    cap = await repo.add_capture(business_id, CaptureInput(content=f"cap {tag}"))
    idea = await repo.add_idea(
        business_id, IdeaInput(title=f"edited-post idea {tag}", capture_ids=(cap.id,), status="used")
    )
    return await repo.save_post(
        business_id,
        PostInput(idea_id=idea.id, post_text="Draft.", network="linkedin", deterministic_compliant=True),
    )


async def _populate(repo, a_id, b_id, marker, sc):
    """Create edits/rejected ideas for A, foreign ones for B; return A's target idea."""
    post_a = await _add_post(repo, a_id, "a")
    stored_edits = []
    for prev, new in sc["edits"]:
        row = await repo.add_owner_edit(a_id, post_a.id, prev, new)
        stored_edits.append((row.previous_text, row.new_text))
    for text in sc["rejected"]:
        idea = await repo.add_idea(a_id, IdeaInput(title=text))
        await repo.update_idea_status(a_id, idea.id, "rejected")
    for text, status in sc["other_ideas"]:
        await repo.add_idea(a_id, IdeaInput(title=text, status=status))

    post_b = await _add_post(repo, b_id, "b")
    for i in range(sc["n_foreign"]):
        await repo.add_owner_edit(b_id, post_b.id, f"{marker} prev {i}", f"{marker} new {i}")
        idea = await repo.add_idea(b_id, IdeaInput(title=f"{marker} rejected {i}"))
        await repo.update_idea_status(b_id, idea.id, "rejected")

    cap = await repo.add_capture(a_id, CaptureInput(content="Target capture body"))
    target = await repo.add_idea(
        a_id, IdeaInput(title="Target concept ¿qué?", capture_ids=(cap.id,))
    )
    return target, cap, stored_edits


async def _cleanup(session_factory, ids):
    async with session_factory() as c:
        await c.execute(delete(ContentPost).where(ContentPost.business_id.in_(ids)))
        await c.execute(delete(Business).where(Business.id.in_(ids)))
        await c.commit()


NEBIUS_SETTINGS = Settings(
    _env_file=None,
    DATABASE_URL="postgresql+asyncpg://u:p@h/db",
    NEBIUS_API_KEY="test-key",
    NEBIUS_TEXT_MODEL="acme/text-test",
)


# Feature: skeleton-core, Property 8: Generator Context Assembly
# Validates: Requirements 5.2, 7.2, 14.3
#
# One test, two layers on the same stored scenario (seeding a scenario is most of the cost, so it is done once
# per example): layer 1 spies on the payload with ``FakeGenerator``; layer 2 renders the pack's real generation
# prompt through ``NebiusGenerator`` wired to a ``FakeNebiusClient``. Both layers keep every assertion.
@settings(max_examples=100, deadline=None)
@given(sc=_scenario)
async def test_generator_context_contains_all_memory(session_factory, sc):
    marker, ids = await _seed(session_factory, sc)
    a_id, b_id = ids
    try:
        async with session_factory() as session:
            repo = ContentRepository(session)
            target, cap, stored_edits = await _populate(repo, a_id, b_id, marker, sc)
            # -- layer 1: the payload handed to the generator ------------------------------------------------
            gen = FakeGenerator.with_sources("A post.", [])
            await generate_content(
                GenerationDeps(repo, gen, FakeLLMReviewer(), PACK), a_id, target.id, sc["network"]
            )
            (call,) = gen.calls
            # Voice samples: all of them (duplicates preserved).
            assert Counter(call.profile.voice_samples) == Counter(sc["voice"])
            assert len(call.profile.voice_samples) == len(sc["voice"])
            # Owner edits: every stored edit, in stored order, nothing more.
            got_edits = [(e.previous_text, e.new_text) for e in call.memory.owner_edits]
            assert Counter(got_edits) == Counter(stored_edits)
            assert got_edits == stored_edits
            # Rejected ideas: exactly the rejected concepts, not new/used ones.
            assert Counter(call.memory.rejected_ideas) == Counter(sc["rejected"])
            # No leakage from the other business.
            leaked = [
                t
                for t in [
                    *call.profile.voice_samples,
                    *call.memory.rejected_ideas,
                    *(x for e in got_edits for x in e),
                ]
                if marker in t
            ]
            assert leaked == []
            assert call.profile.business_id == a_id
            # Request echo.
            assert call.idea.id == target.id
            assert call.idea.title == target.title
            assert [c.id for c in call.captures] == [cap.id]
            assert call.network.slug == sc["network"]
            # -- layer 2: the rendered prompt (a second idea over the same capture and the same memory) -----
            second = await repo.add_idea(a_id, IdeaInput(title=target.title, capture_ids=(cap.id,)))
            client = FakeNebiusClient([RawPost(post_text="A post.", claims=[])])
            generator = NebiusGenerator(client, NEBIUS_SETTINGS, business_id=a_id)
            await generate_content(
                GenerationDeps(repo, generator, FakeLLMReviewer(), PACK),
                a_id,
                second.id,
                sc["network"],
            )
            (nebius_call,) = client.calls
            prompt = nebius_call.messages[0]["content"]
            for text in sc["voice"]:
                assert text in prompt
            for prev, new in stored_edits:
                assert prev in prompt
                assert new in prompt
            for text in sc["rejected"]:
                assert text in prompt
            assert target.title in prompt
            assert cap.content in prompt
            assert marker not in prompt
    finally:
        await _cleanup(session_factory, ids)
