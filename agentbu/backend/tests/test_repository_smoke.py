"""Smoke tests for MemoryRepository: business scoping and the privacy boundary of captures.

The cases of ideas and posts left the base with the lean-base spec; the app that owns those tables tests them.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import delete

from agentbu.models import Business
from agentbu.repository import (
    CaptureInput,
    MemoryRepository,
    NebiusLogInput,
    NotFoundError,
    PersonalCaptureError,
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
        await s.execute(delete(Business).where(Business.id.in_(ids)))
        await s.commit()


@pytest.fixture
async def repo(session_factory):
    async with session_factory() as s:
        yield MemoryRepository(s)


async def test_captures_are_business_scoped(repo, businesses):
    a, b = businesses
    cap = await repo.add_capture(a, CaptureInput(content="quarterly taxes"))
    cap_id = cap.id

    assert await repo.get_capture_ids(a) == {cap_id}
    assert await repo.get_capture_ids(b) == set()
    assert [c.id for c in await repo.list_captures(a)] == [cap_id]
    assert await repo.list_captures(b) == []
    assert (await repo.get_capture(a, cap_id)).id == cap_id
    with pytest.raises(NotFoundError):  # another business's capture behaves like a missing one
        await repo.get_capture(b, cap_id)
    assert set(await repo.get_capture_trust(a)) == {cap_id}
    assert await repo.get_capture_trust(b) == {}

    await repo.log_nebius_call(a, NebiusLogInput("m", 1, 2, Decimal("0.0001"), 10, "generation"))
    assert len(await repo.list_nebius_logs(a)) == 1
    assert await repo.list_nebius_logs(b) == []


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
