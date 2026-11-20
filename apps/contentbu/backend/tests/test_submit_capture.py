"""Integration tests for submit_capture (fakes only, real test DB)."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, func, select

from contentbu.components import (
    Classification,
    FakeClassifier,
    FakeIdeaGenerator,
    IdeaConcept,
)
from agentbu.components.nebius import NebiusAPIError
from agentbu.models import Business, DiscardedCounter
from contentbu.models import Idea
from agentbu.repository import BusinessProfileInput, NotFoundError
from contentbu.repository import ContentRepository
from contentbu.services import CaptureDeps, submit_capture

pytestmark = pytest.mark.integration

SECRET = "my kid's birthday party plans"


@pytest.fixture
async def env(session_factory):
    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(name="Test Co", topics=("tax",), audience=("smb",)),
        )
        yield repo, business.id, session
    async with session_factory() as cleanup:
        await cleanup.execute(delete(Business).where(Business.id == business.id))
        await cleanup.commit()


def _deps(repo, classifier, generator=None):
    return CaptureDeps(repo, classifier, generator or FakeIdeaGenerator())


async def _count(session, model, business_id):
    return await session.scalar(
        select(func.count()).select_from(model).where(model.business_id == business_id)
    )


async def test_business_relevant_creates_capture_and_idea(env):
    repo, bid, _ = env
    clf = FakeClassifier(default=Classification.BUSINESS_RELEVANT)
    gen = FakeIdeaGenerator([IdeaConcept(title="Quarterly taxes explained")])
    out = await submit_capture(_deps(repo, clf, gen), bid, "quarterly tax deadlines")
    assert out.idea is not None and out.discarded_count is None
    assert out.idea.status == "new"
    assert out.idea.title == "Quarterly taxes explained"
    assert [c.content for c in out.idea.captures] == ["quarterly tax deadlines"]
    assert out.idea.captures[0].source_type == "manual"
    caps = await repo.list_captures(bid)
    assert len(caps) == 1 and caps[0].classification == "business_relevant"
    assert clf.contexts[0].topics == ("tax",) and clf.contexts[0].audience == ("smb",)


async def test_personal_discards_and_persists_nothing(env):
    repo, bid, session = env
    clf = FakeClassifier(default=Classification.PERSONAL)
    gen = FakeIdeaGenerator()
    out = await submit_capture(_deps(repo, clf, gen), bid, SECRET)
    assert out.discarded_count == 1 and out.override_available is True
    assert out.idea is None
    assert SECRET not in out.model_dump_json()
    assert await repo.list_captures(bid) == []
    assert await _count(session, Idea, bid) == 0
    assert gen.call_count == 0


async def test_multiple_personals_count_up(env):
    repo, bid, _ = env
    clf = FakeClassifier(default=Classification.PERSONAL)
    counts = [
        (await submit_capture(_deps(repo, clf), bid, f"personal {i}")).discarded_count
        for i in range(3)
    ]
    assert counts == [1, 2, 3]


async def test_override_skips_classifier_and_keeps_counter(env):
    repo, bid, session = env
    clf = FakeClassifier()  # any call would raise FakeScriptExhaustedError
    out = await submit_capture(_deps(repo, clf), bid, "owner says relevant", True)
    assert clf.contents == []
    assert out.idea is not None
    assert len(await repo.list_captures(bid)) == 1
    assert await _count(session, DiscardedCounter, bid) == 0


async def test_personal_then_override_counts_once_and_stores_once(env):
    repo, bid, session = env
    clf = FakeClassifier([Classification.PERSONAL])
    first = await submit_capture(_deps(repo, clf), bid, "borderline")
    assert first.discarded_count == 1
    second = await submit_capture(_deps(repo, clf), bid, "borderline", True)
    assert second.idea is not None
    assert clf.contents == ["borderline"]  # not re-classified
    counter = await session.scalar(
        select(DiscardedCounter.count).where(DiscardedCounter.business_id == bid)
    )
    assert counter == 1
    assert len(await repo.list_captures(bid)) == 1


async def test_idea_generation_failure_keeps_capture_without_idea(env):
    repo, bid, session = env
    clf = FakeClassifier(default=Classification.BUSINESS_RELEVANT)
    gen = FakeIdeaGenerator([NebiusAPIError()])
    with pytest.raises(NebiusAPIError):
        await submit_capture(_deps(repo, clf, gen), bid, "keep me")
    assert [c.content for c in await repo.list_captures(bid)] == ["keep me"]
    assert await _count(session, Idea, bid) == 0


async def test_classifier_failure_persists_nothing(env):
    repo, bid, session = env
    clf = FakeClassifier([NebiusAPIError()])
    with pytest.raises(NebiusAPIError):
        await submit_capture(_deps(repo, clf), bid, "x")
    assert await repo.list_captures(bid) == []
    assert await _count(session, DiscardedCounter, bid) == 0


async def test_unknown_business_raises_not_found(env):
    from uuid import uuid4

    repo, _, _ = env
    with pytest.raises(NotFoundError):
        await submit_capture(_deps(repo, FakeClassifier()), uuid4(), "x")
