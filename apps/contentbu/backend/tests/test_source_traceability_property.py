"""Property test: only claims with a valid source capture are retained and saved.

Runs ``generate_content`` against the real test Postgres with a FakeGenerator
whose claims reference a mix of this business's captures (in several UUID
spellings), unknown UUIDs, another business's captures and malformed strings.
The oracle normalises every id through ``uuid.UUID``.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import delete, func, select

from contentbu.components import FakeGenerator, FakeLLMReviewer
from agentbu.models import Business
from contentbu.models import Claim, ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import IdeaInput, ContentRepository
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import GenerationDeps, generate_content
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")

_FORMATS = ("canonical", "upper", "braces", "urn", "hex")
_MALFORMED = st.sampled_from(
    ["", " ", "   ", "not-a-uuid", "\t\n", "12345", "null", "{}", "zzzzzzzz-zzzz-zzzz-zzzz-zzzzzzzzzzzz"]
)


def _format(u: UUID, fmt: str) -> str:
    return {
        "canonical": str(u),
        "upper": str(u).upper(),
        "braces": "{" + str(u) + "}",
        "urn": "urn:uuid:" + str(u),
        "hex": u.hex,
    }[fmt]


# A claim spec: (kind, index/payload, format)
_claim_spec = st.one_of(
    st.tuples(st.just("own"), st.integers(0, 2), st.sampled_from(_FORMATS)),
    st.tuples(st.just("foreign"), st.integers(0, 2), st.sampled_from(_FORMATS)),
    st.tuples(st.just("random"), st.integers(0, 0), st.sampled_from(_FORMATS)),
    st.tuples(st.just("malformed"), _MALFORMED, st.just("canonical")),
    st.tuples(st.just("truncated"), st.integers(1, 35), st.just("canonical")),
)


# Feature: skeleton-core, Property 2: Source Traceability
# Validates: Requirements 7.4, 8.1, 8.2
@settings(max_examples=100, deadline=None)
@given(specs=st.lists(_claim_spec, max_size=10))
async def test_only_valid_source_claims_are_retained(session_factory, specs):
    async with session_factory() as setup:
        repo = ContentRepository(setup)
        biz, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Trace Co")
        )
        other, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Other Trace Co")
        )
        biz_id, other_id = biz.id, other.id
    try:
        async with session_factory() as session:
            repo = ContentRepository(session)
            own = [
                (await repo.add_capture(biz_id, CaptureInput(content=f"own {i}"))).id
                for i in range(3)
            ]
            foreign = [
                (await repo.add_capture(other_id, CaptureInput(content=f"theirs {i}"))).id
                for i in range(3)
            ]
            idea = await repo.add_idea(
                biz_id, IdeaInput(title="Trace idea", capture_ids=(own[0],))
            )

            raw_claims: list[RawClaim] = []
            for n, (kind, payload, fmt) in enumerate(specs):
                if kind == "own":
                    sid = _format(own[payload], fmt)
                elif kind == "foreign":
                    sid = _format(foreign[payload], fmt)
                elif kind == "random":
                    sid = _format(uuid4(), fmt)
                elif kind == "malformed":
                    sid = payload
                else:  # truncated own uuid
                    sid = str(own[0])[:payload]
                raw_claims.append(RawClaim(text=f"claim {n}", source_capture_id=sid))

            # Oracle: normalise through uuid.UUID; valid iff it is one of OUR captures.
            own_set = set(own)
            expected_kept: list[tuple[str, UUID]] = []
            expected_dropped: list[str] = []
            for c in raw_claims:
                try:
                    cid = UUID(c.source_capture_id)
                except ValueError:
                    expected_dropped.append(c.text)
                    continue
                if cid in own_set:
                    expected_kept.append((c.text, cid))
                else:
                    expected_dropped.append(c.text)

            gen = FakeGenerator([RawPost(post_text="A post.", claims=raw_claims)])
            res = await generate_content(
                GenerationDeps(repo, gen, FakeLLMReviewer(), PACK),
                biz_id,
                idea.id,
                "linkedin",
            )

            saved = [(c.text, c.source_capture_id) for c in res.post.claims]
            assert saved == expected_kept
            assert [d.text for d in res.dropped_claims] == expected_dropped
            assert len(res.dropped_claims) == len(expected_dropped)
            assert all(cid in own_set for _, cid in saved)
            assert not any(cid in set(foreign) for _, cid in saved)
            dropped_texts = set(expected_dropped)
            assert not any(t in dropped_texts for t, _ in saved)

            db_rows = (
                await session.execute(
                    select(Claim.text, Claim.source_capture_id)
                    .join(ContentPost, Claim.content_post_id == ContentPost.id)
                    .where(ContentPost.business_id == biz_id)
                )
            ).all()
            assert sorted(db_rows, key=lambda r: r[0]) == sorted(
                expected_kept, key=lambda r: r[0]
            )
            assert len(db_rows) == len(expected_kept)
    finally:
        async with session_factory() as cleanup:
            await cleanup.execute(
                delete(ContentPost).where(ContentPost.business_id.in_([biz_id, other_id]))
            )
            await cleanup.execute(delete(Business).where(Business.id.in_([biz_id, other_id])))
            await cleanup.commit()
