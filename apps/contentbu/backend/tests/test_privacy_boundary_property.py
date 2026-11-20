"""Property test: the privacy boundary of ``submit_capture``.

Fakes only (no network), real test Postgres. A fresh business per example;
a generated sequence of submissions is replayed through ``submit_capture`` and
the resulting database state is compared with an independent model.

Oracle (independent model, computed from the generated ops alone):

* An op is ``(base_index, classification, owner_override)``. Its content is the
  unique, traceable string of its base (``"<k> text"``), so the same content can
  be submitted twice (personal first, then resubmitted with override).
* Override ops skip the classifier, so their classification is never used.
* Non-override ops are classified; the classifier script is the ordered list of
  those classifications.
* Stored  = override ops + non-override business_relevant ops (in order).
* Discarded_Counter = number of non-override ops classified personal.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import delete, select

from contentbu.components import (
    Classification,
    FakeClassifier,
    FakeIdeaGenerator,
    IdeaConcept,
)
from agentbu.models import Business, DiscardedCounter
from agentbu.repository import BusinessProfileInput
from contentbu.repository import ContentRepository
from contentbu.services import CaptureDeps, submit_capture

pytestmark = pytest.mark.integration

# Includes Spanish / unicode; excludes "<" so the "<k>" trace tag stays unique.
_text = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",), blacklist_characters="\x00<"
    ),
    max_size=30,
) | st.sampled_from(["¿Cuánto cobra el IRS?", "reparación de techo ñandú", "日本語 ✓"])

_op = st.tuples(
    st.integers(0, 3),  # base content index
    st.sampled_from([Classification.BUSINESS_RELEVANT, Classification.PERSONAL]),
    st.booleans(),  # owner_override
)


@st.composite
def _scenario(draw):
    bases = draw(st.lists(_text, min_size=4, max_size=4))
    ops = draw(st.lists(_op, min_size=1, max_size=10))
    # Sometimes force "personal, then the same content resubmitted with override".
    if draw(st.booleans()):
        k = draw(st.integers(0, 3))
        ops = ops + [(k, Classification.PERSONAL, False), (k, Classification.PERSONAL, True)]
    contents = [f"<{i}> {t}" for i, t in enumerate(bases)]
    return contents, ops


# Feature: skeleton-core, Property 1: Privacy Boundary
# Validates: Requirements 2.5, 3.1, 3.2, 3.4, 12.4
@settings(max_examples=100, deadline=None)
@given(scenario=_scenario())
async def test_privacy_boundary_no_personal_capture_persisted(session_factory, scenario):
    contents, ops = scenario

    # ---- independent model of expected state ----
    classified = [(contents[b], c) for b, c, ov in ops if not ov]
    expected_stored = [
        contents[b]
        for b, c, ov in ops
        if ov or c is Classification.BUSINESS_RELEVANT
    ]
    expected_discards = sum(1 for _, c in classified if c is Classification.PERSONAL)
    ever_stored = set(expected_stored)
    never_stored = {
        contents[b] for b, c, ov in ops
    } - ever_stored  # personal-only, never overridden

    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(name=f"pb-{uuid4()}", topics=("tax",), audience=("smb",)),
        )
        bid = business.id
        try:
            clf = FakeClassifier([c for _, c in classified])
            gen = FakeIdeaGenerator(
                default=lambda capture, ctx: IdeaConcept(title=f"idea: {capture.content}")
            )
            deps = CaptureDeps(repo, clf, gen)

            responses = []
            for b, c, ov in ops:
                out = await submit_capture(deps, bid, contents[b], ov)
                responses.append((b, c, ov, out))

            captures = await repo.list_captures(bid)
            ideas = await repo.list_ideas(bid)
            counter = await session.scalar(
                select(DiscardedCounter.count).where(DiscardedCounter.business_id == bid)
            )

            # Every stored capture is business_relevant; stored set == model.
            assert all(cap.classification == "business_relevant" for cap in captures)
            assert sorted(cap.content for cap in captures) == sorted(expected_stored)
            # Personal-only content never appears in captures or ideas.
            for secret in never_stored:
                assert all(cap.content != secret for cap in captures)
                assert all(secret not in i.title for i in ideas)
                assert all(secret not in c2.content for i in ideas for c2 in i.captures)

            # Counter oracle: personal-classified, non-override submissions.
            assert (counter or 0) == expected_discards

            # Responses: personal -> count only, no content, no idea.
            running = 0
            for b, c, ov, out in responses:
                if not ov and c is Classification.PERSONAL:
                    running += 1
                    assert out.idea is None
                    assert out.discarded_count == running
                    assert contents[b] not in out.model_dump_json()
                else:
                    assert out.idea is not None and out.discarded_count is None

            # Ideas come only from stored captures; none from a personal capture.
            stored_ids = {cap.id for cap in captures}
            assert len(ideas) == len(expected_stored)
            for idea in ideas:
                assert idea.captures and {c2.id for c2 in idea.captures} <= stored_ids
                assert all(
                    c2.classification == "business_relevant" for c2 in idea.captures
                )

            # Classifier saw exactly the non-override submissions, in order.
            assert clf.contents == [t for t, _ in classified]
            assert gen.call_count == len(expected_stored)
        finally:
            async with session_factory() as cleanup:
                await cleanup.execute(delete(Business).where(Business.id == bid))
                await cleanup.commit()
