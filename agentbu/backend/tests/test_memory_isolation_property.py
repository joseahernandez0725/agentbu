"""Property test: the base's memory is isolated per business (no cross-business leakage).

Drives the real ``MemoryRepository`` against the test Postgres with generated data for two businesses (captures, discarded
captures, Nebius call logs), then checks that every scoped query returns exactly that business's rows and none of
the other's, and that a lookup of the other business's capture behaves like a missing one.

The ideas, posts and edits of an app are covered by the same property in that app's suite (lean-base spec).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

import pytest
from hypothesis import given, settings, strategies as st
from sqlalchemy import delete

from agentbu.models import Business
from agentbu.repository import CaptureInput, MemoryRepository, NebiusLogInput, NotFoundError

pytestmark = pytest.mark.integration

_text = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"),
    min_size=1,
    max_size=40,
)


@dataclass(frozen=True)
class BusinessSpec:
    captures: tuple[str, ...]
    discarded: int  # how many personal captures were discarded
    logs: tuple[int, ...]  # input_tokens of each Nebius log


_business = st.builds(
    BusinessSpec,
    captures=st.lists(_text, max_size=3).map(tuple),
    discarded=st.integers(0, 3),
    logs=st.lists(st.integers(0, 10_000), max_size=3).map(tuple),
)


@dataclass
class Populated:
    business_id: UUID
    capture_ids: set[UUID]
    log_ids: set[UUID]


async def _populate(repo: MemoryRepository, bid: UUID, spec: BusinessSpec) -> Populated:
    caps = {(await repo.add_capture(bid, CaptureInput(content=c))).id for c in spec.captures}
    for _ in range(spec.discarded):
        await repo.increment_discarded(bid)
    for tokens in spec.logs:
        await repo.log_nebius_call(bid, NebiusLogInput("m", tokens, 1, Decimal("0.0001"), 5, "generation"))
    return Populated(bid, caps, {log.id for log in await repo.list_nebius_logs(bid)})


# Feature: skeleton-core, Property 4: Memory Isolation (the base's tables)
# Validates: Requirements 1.3, 2.4, 4.3, 6.3, 16.2
@settings(max_examples=100, deadline=None)
@given(spec_a=_business, spec_b=_business)
async def test_memory_isolation_no_cross_business_leakage(session_factory, spec_a, spec_b):
    async with session_factory() as setup:
        biz_a = Business(style_pack="acme")
        biz_b = Business(style_pack="other")
        setup.add_all([biz_a, biz_b])
        await setup.commit()
        a_id, b_id = biz_a.id, biz_b.id

    try:
        async with session_factory() as session:
            repo = MemoryRepository(session)
            a = await _populate(repo, a_id, spec_a)
            b = await _populate(repo, b_id, spec_b)

            for (mine, my_spec), (theirs, _) in (((a, spec_a), (b, spec_b)), ((b, spec_b), (a, spec_a))):
                bid = mine.business_id
                assert {c.id for c in await repo.list_captures(bid)} == mine.capture_ids
                assert await repo.get_capture_ids(bid) == mine.capture_ids
                assert set(await repo.get_capture_trust(bid)) == mine.capture_ids
                assert {log.id for log in await repo.list_nebius_logs(bid)} == mine.log_ids
                assert not mine.log_ids & theirs.log_ids
                assert await repo.get_discarded_count(bid) == my_spec.discarded
                for cap_id in theirs.capture_ids:
                    with pytest.raises(NotFoundError):
                        await repo.get_capture(bid, cap_id)
    finally:
        async with session_factory() as cleanup:
            await cleanup.execute(delete(Business).where(Business.id.in_([a_id, b_id])))
            await cleanup.commit()
