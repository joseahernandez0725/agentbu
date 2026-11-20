"""Property test: advisory LLM flags never change deterministic compliance or block a post.

Runs ``generate_content`` against the real test Postgres with the pack's REAL
deterministic checks. The reviewer and generator are fakes (no network). For
each example the same post is generated twice on equivalent ideas: once with
arbitrary advisory flags and once with none. Compliance must be identical,
must equal an independently computed ``RuleChecker`` report, and the flagged
post must still be saved as a draft with every flag attached.
"""

from __future__ import annotations

from uuid import UUID

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from agentbu.checks import RuleChecker, non_compliance_reason
from contentbu.components import FakeGenerator, FakeLLMReviewer
from contentbu.components.protocols import AdvisoryFlag
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import IdeaInput, ContentRepository
from agentbu.schemas import RetainedClaim
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import (
    GenerationDeps,
    InvalidTransitionError,
    approve_post,
    generate_content,
)
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")

_ALPHABET = st.one_of(
    st.characters(
        blacklist_categories=("Cs", "Cc", "Zl", "Zp", "Nd"), blacklist_characters=("\x00",)
    ),
    st.sampled_from(list("áéíóúñÑ¿¡üÜ")),
)
_words = st.text(_ALPHABET, min_size=1, max_size=60)
_dup = st.sampled_from(["tone", "Hola, claro", "¿Qué tal?", "año fiscal"])
_flag_text = st.one_of(_words, _dup)
_flag = st.builds(AdvisoryFlag, rule=_flag_text, reason=_flag_text)
_flags = st.lists(_flag, max_size=6)
# Duplicates: also repeat a whole flag.
_flags_with_dups = st.tuples(_flags, st.booleans()).map(
    lambda t: t[0] + t[0][:1] if t[1] else t[0]
)

_digits = st.sampled_from(["7", "15", "999", "2026"])
_scenario = st.fixed_dictionaries(
    {
        "network": st.sampled_from(["linkedin", "x"]),
        # clean | long (over the limit) | uncovered (digits, no claim covers) | covered
        "kind": st.sampled_from(["clean", "long", "uncovered", "covered"]),
        "base": _words,
        "digits": _digits,
        "n_claims": st.integers(0, 3),
        "ghost_claim": st.booleans(),  # a claim with an unresolvable source (dropped)
        "flags": _flags_with_dups,
    }
)


def _build_post(sc, network_max, cap_id, ghost_id) -> RawPost:
    text = sc["base"]
    claim_texts = [f"claim {i}" for i in range(sc["n_claims"])]
    if sc["kind"] == "long":
        text = text + "x" * (network_max + 1)
    elif sc["kind"] == "uncovered":
        text = f"{text} {sc['digits']}"
    elif sc["kind"] == "covered":
        text = f"{text} {sc['digits']}"
        claim_texts = [f"figure {sc['digits']}"] + claim_texts
    claims = [RawClaim(text=t, source_capture_id=str(cap_id)) for t in claim_texts]
    if sc["ghost_claim"]:
        claims.append(RawClaim(text=f"ghost {sc['digits']}", source_capture_id=ghost_id))
    return RawPost(post_text=text, claims=claims)


async def _cleanup(session_factory, business_id):
    async with session_factory() as c:
        await c.execute(delete(ContentPost).where(ContentPost.business_id == business_id))
        await c.execute(delete(Business).where(Business.id == business_id))
        await c.commit()


async def _load_post(session, post_id) -> ContentPost:
    return await session.scalar(
        select(ContentPost)
        .where(ContentPost.id == post_id)
        .options(selectinload(ContentPost.advisory_flags))
        .execution_options(populate_existing=True)
    )


# Feature: skeleton-core, Property 9: Advisory Non-Blocking
# Validates: Requirements 10.4, 11.10
@settings(max_examples=100, deadline=None)
@given(sc=_scenario)
async def test_advisory_flags_are_non_blocking(session_factory, sc):
    async with session_factory() as s:
        repo = ContentRepository(s)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Advisory Co")
        )
        business_id = business.id
    try:
        async with session_factory() as session:
            repo = ContentRepository(session)
            cap = await repo.add_capture(business_id, CaptureInput(content="Source body"))
            ideas = [
                await repo.add_idea(
                    business_id, IdeaInput(title=f"Idea {i}", capture_ids=(cap.id,))
                )
                for i in range(2)
            ]
            network = PACK.network(sc["network"])
            ghost = "00000000-0000-4000-8000-000000000000"
            raw = _build_post(sc, network.max_length, cap.id, ghost)

            # Independent deterministic report (only the claim with a real source is retained).
            retained = [
                RetainedClaim(text=c.text, source_capture_id=UUID(c.source_capture_id))
                for c in raw.claims
                if c.source_capture_id == str(cap.id)
            ]
            expected = RuleChecker(PACK.deterministic_checks).check(
                raw.post_text, retained, network
            )
            expected_reason = non_compliance_reason(expected)

            flags = list(sc["flags"])
            results = []
            for idea, rev_flags in zip(ideas, (flags, []), strict=True):
                reviewer = FakeLLMReviewer(default=list(rev_flags))
                deps = GenerationDeps(repo, FakeGenerator(default=raw), reviewer, PACK)
                results.append(await generate_content(deps, business_id, idea.id, sc["network"]))
            flagged, unflagged = (r.post for r in results)

            # Never blocked: saved as a draft, idea used.
            for idea, post in zip(ideas, (flagged, unflagged), strict=True):
                assert post.status == "draft"
                assert (await repo.get_idea(business_id, idea.id)).status == "used"

            # Compliance unchanged by flags and equal to the independent report.
            assert flagged.deterministic_compliant == unflagged.deterministic_compliant
            assert flagged.non_compliance_reason == unflagged.non_compliance_reason
            assert flagged.deterministic_compliant == expected.compliant
            assert flagged.non_compliance_reason == expected_reason

            # Every reviewer flag is attached (rule/reason preserved, count equal).
            assert len(flagged.advisory_flags) == len(flags)
            assert sorted((f.rule, f.reason) for f in flagged.advisory_flags) == sorted(
                (f.rule, f.reason) for f in flags
            )
            assert unflagged.advisory_flags == []

            # Approval depends only on the deterministic report, never on flags.
            if expected.compliant:
                approved = await approve_post(repo, business_id, flagged.id)
                assert approved.status == "approved"
                assert len(approved.advisory_flags) == len(flags)
                async with session_factory() as check:
                    again = await _load_post(check, flagged.id)
                    assert again.status == "approved"
                    assert len(again.advisory_flags) == len(flags)
                    assert again.deterministic_compliant == expected.compliant
            else:
                # Same refusal with or without flags (the deterministic gate, not the flags).
                for post in (flagged, unflagged):
                    with pytest.raises(InvalidTransitionError):
                        await approve_post(repo, business_id, post.id)
                    assert (await repo.get_post(business_id, post.id)).status == "draft"
    finally:
        await _cleanup(session_factory, business_id)
