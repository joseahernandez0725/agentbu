"""Integration tests for generate_content (fakes only, real test DB, no network)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select

from contentbu.components import FakeGenerator, FakeLLMReviewer
from contentbu.components.fakes import canned_post
from agentbu.components.nebius import (
    NebiusAPIError,
    NebiusParseError,
    NebiusTimeoutError,
)
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput, NotFoundError
from contentbu.repository import IdeaInput, ContentRepository
from contentbu.services import (
    GenerationDeps,
    InvalidTransitionError,
    UnknownNetworkError,
    generate_content,
)
from contentbu.pack import load_style_pack

pytestmark = pytest.mark.integration

PACK = load_style_pack("professional-services")


async def _wipe(session, business_id):
    # Posts (and their claims) first: claims reference captures.
    await session.execute(delete(ContentPost).where(ContentPost.business_id == business_id))
    await session.execute(delete(Business).where(Business.id == business_id))
    await session.commit()


@pytest.fixture
async def env(session_factory):
    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(name="Gen Co", voice_samples=("Plain and direct.",)),
        )
        cap = await repo.add_capture(business.id, CaptureInput(content="Q2 due 15"))
        idea = await repo.add_idea(
            business.id, IdeaInput(title="Quarterly taxes", capture_ids=(cap.id,))
        )
        yield repo, business.id, cap.id, idea.id, session
    async with session_factory() as cleanup:
        await _wipe(cleanup, business.id)
        await cleanup.commit()


def _deps(repo, generator, reviewer=None):
    return GenerationDeps(repo, generator, reviewer or FakeLLMReviewer(), PACK)


async def _posts(session, bid):
    return await session.scalar(
        select(func.count()).select_from(ContentPost).where(ContentPost.business_id == bid)
    )


async def test_happy_path(env):
    repo, bid, cap, idea_id, session = env
    gen = FakeGenerator.with_sources("Taxes are due soon.", [cap])
    reviewer = FakeLLMReviewer.flag_every_post(rule="tone", reason="too stiff")
    res = await generate_content(_deps(repo, gen, reviewer), bid, idea_id, "linkedin")

    post = res.post
    assert post.status == "draft" and post.network == "linkedin"
    assert post.deterministic_compliant is True and post.non_compliance_reason is None
    assert [c.source_capture_id for c in post.claims] == [cap]
    assert [(f.rule, f.reason) for f in post.advisory_flags] == [("tone", "too stiff")]
    assert res.dropped_claims == ()
    assert (await repo.get_idea(bid, idea_id)).status == "used"
    assert reviewer.calls[0][0] == "Taxes are due soon."


async def test_invalid_sources_dropped_and_reported(env):
    repo, bid, cap, idea_id, _ = env
    ghost = str(uuid4())
    gen = FakeGenerator.with_sources("A post.", [cap, ghost, "not-a-uuid"])
    res = await generate_content(_deps(repo, gen), bid, idea_id, "linkedin")

    assert [c.source_capture_id for c in res.post.claims] == [cap]
    assert [d.source_capture_id for d in res.dropped_claims] == [ghost, "not-a-uuid"]
    assert all("unresolved source_capture_id" in d.reason for d in res.dropped_claims)


async def test_uncovered_number_saved_non_compliant(env):
    repo, bid, cap, idea_id, _ = env
    gen = FakeGenerator.with_sources("Pay 999 now.", [cap])  # claim text has no 999
    res = await generate_content(_deps(repo, gen), bid, idea_id, "linkedin")

    assert res.post.status == "draft"
    assert res.post.deterministic_compliant is False
    assert "999" in res.post.non_compliance_reason
    assert (await repo.get_idea(bid, idea_id)).status == "used"


async def test_over_length_non_compliant(env):
    repo, bid, cap, idea_id, _ = env
    gen = FakeGenerator.with_sources("a" * 300, [cap])
    res = await generate_content(_deps(repo, gen), bid, idea_id, "x")

    assert res.post.deterministic_compliant is False
    assert "length_limit" in res.post.non_compliance_reason


async def test_advisory_flag_does_not_change_compliance(env):
    repo, bid, cap, idea_id, _ = env
    gen = FakeGenerator.with_sources("Fine post.", [cap])
    res = await generate_content(
        _deps(repo, gen, FakeLLMReviewer.flag_every_post()), bid, idea_id, "linkedin"
    )
    assert res.post.deterministic_compliant is True
    assert res.post.non_compliance_reason is None
    assert len(res.post.advisory_flags) == 1


@pytest.mark.parametrize("err", [NebiusTimeoutError, NebiusParseError, NebiusAPIError])
@pytest.mark.parametrize("where", ["generator", "reviewer"])
async def test_nebius_error_saves_nothing(env, err, where):
    repo, bid, cap, idea_id, session = env
    if where == "generator":
        gen, rev = FakeGenerator([err()]), FakeLLMReviewer()
    else:
        gen = FakeGenerator.with_sources("ok", [cap])
        rev = FakeLLMReviewer([err()])
    with pytest.raises(err):
        await generate_content(_deps(repo, gen, rev), bid, idea_id, "linkedin")

    assert await _posts(session, bid) == 0
    assert (await repo.get_idea(bid, idea_id)).status == "new"


async def test_foreign_idea_not_found(env, session_factory):
    repo, bid, cap, idea_id, _ = env
    other, _, _ = await repo.upsert_business_profile(
        "professional-services", BusinessProfileInput(name="Other Co")
    )
    try:
        gen = FakeGenerator.with_sources("x", [])
        with pytest.raises(NotFoundError):
            await generate_content(_deps(repo, gen), other.id, idea_id, "linkedin")
        with pytest.raises(NotFoundError):
            await generate_content(_deps(repo, gen), bid, uuid4(), "linkedin")
        assert gen.call_count == 0
    finally:
        async with session_factory() as s:
            await _wipe(s, other.id)
            await s.commit()


@pytest.mark.parametrize("status", ["used", "rejected"])
async def test_non_new_idea_conflict(env, status):
    repo, bid, cap, idea_id, session = env
    await repo.update_idea_status(bid, idea_id, status)
    gen = FakeGenerator.with_sources("x", [cap])
    with pytest.raises(InvalidTransitionError):
        await generate_content(_deps(repo, gen), bid, idea_id, "linkedin")
    assert gen.call_count == 0 and await _posts(session, bid) == 0


async def test_unknown_network(env):
    repo, bid, cap, idea_id, session = env
    gen = FakeGenerator.with_sources("x", [cap])
    with pytest.raises(UnknownNetworkError):
        await generate_content(_deps(repo, gen), bid, idea_id, "myspace")
    assert gen.call_count == 0
    assert (await repo.get_idea(bid, idea_id)).status == "new"


async def test_generator_receives_memory(env):
    repo, bid, cap, idea_id, _ = env
    rejected = await repo.add_idea(bid, IdeaInput(title="Bad idea", status="rejected"))
    first = await repo.add_idea(bid, IdeaInput(title="Earlier", capture_ids=(cap,)))
    gen0 = FakeGenerator.with_sources("Earlier post.", [cap])
    earlier = await generate_content(_deps(repo, gen0), bid, first.id, "linkedin")
    await repo.add_owner_edit(bid, earlier.post.id, "Earlier post.", "Edited post.")

    gen = FakeGenerator([canned_post("New post.", [cap])])
    await generate_content(_deps(repo, gen), bid, idea_id, "x")

    call = gen.calls[0]
    assert call.profile.voice_samples == ["Plain and direct."]
    assert [(e.previous_text, e.new_text) for e in call.memory.owner_edits] == [
        ("Earlier post.", "Edited post.")
    ]
    assert call.memory.rejected_ideas == [rejected.title]
    assert call.network.slug == "x"
    assert [c.id for c in call.captures] == [cap]
    assert call.idea.id == idea_id
