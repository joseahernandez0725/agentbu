"""Live-test follow-ups: networks endpoint, idea title/summary, structured failed checks.

Fakes only: no live Nebius calls. The database is the real test database.
"""

from __future__ import annotations

import datetime as dt
import re
from uuid import UUID, uuid4

import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import delete

from capture_support import bearer, issue_token

from contentbu.api.app import create_app
from contentbu.components import (
    FakeClassifier,
    FakeGenerator,
    FakeIdeaGenerator,
    FakeLLMReviewer,
    FakeNebiusClient,
    NebiusGenerator,
)
from contentbu.components.idea_generator import NebiusIdeaGenerator
from contentbu.components.protocols import Classification, IdeaConcept
from agentbu.config import Settings
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import IdeaInput, ContentRepository
from agentbu.schemas import BusinessProfileOut, CaptureOut
from contentbu.schemas import (
    TITLE_MAX_LENGTH,
    GenerationMemory,
    IdeaOut,
    clip_title,
)
from contentbu.services import (
    CaptureDeps,
    EditDeps,
    GenerationDeps,
    InvalidTransitionError,
    approve_post,
    edit_post,
    generate_content,
    submit_capture,
)
from contentbu.pack import load_style_pack

PACK = load_style_pack("professional-services")
NOW = dt.datetime(2026, 11, 10, tzinfo=dt.UTC)
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


# -- clip_title (pure) ----------------------------------------------------------------


@given(st.text(max_size=400))
def test_clip_title_never_exceeds_the_limit(text):
    clipped = clip_title(text)
    assert len(clipped) <= TITLE_MAX_LENGTH
    if len(" ".join(text.split())) <= TITLE_MAX_LENGTH:
        assert clipped == " ".join(text.split())


def test_clip_title_cuts_at_a_word_boundary():
    clipped = clip_title("word " * 40)
    assert clipped.endswith("…") and len(clipped) <= 80
    assert "wor…" not in clipped


def test_clip_title_cuts_one_long_word_hard():
    assert len(clip_title("x" * 500)) == 80


def test_idea_concept_clips_title_and_keeps_summary_separate():
    idea = IdeaConcept(title="T" * 200, summary="  Why it matters.  ")
    assert len(idea.title) == 80
    assert idea.summary == "Why it matters."


# -- NebiusIdeaGenerator --------------------------------------------------------------


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, DATABASE_URL="postgresql+asyncpg://u:p@h/db", NEBIUS_API_KEY="k"
    )


def _capture(bid: UUID) -> CaptureOut:
    return CaptureOut(
        id=uuid4(),
        business_id=bid,
        source_type="manual",
        content="Q2 estimated payment is due June 15",
        classification="business_relevant",
        created_at=NOW,
    )


async def test_idea_generator_returns_separate_title_and_summary(settings):
    bid = uuid4()
    long_title = "How quarterly estimated taxes work for freelancers and why June matters " * 2
    fake = FakeNebiusClient(
        [{"ideas": [{"title": long_title, "summary": "A short explainer.", "source_capture_ids": []}]}]
    )
    gen = NebiusIdeaGenerator(
        fake, settings, business_id=bid, style_pack=PACK, business_name="ContaBu"
    )
    from contentbu.components.protocols import BusinessContext

    idea = await gen.generate(_capture(bid), BusinessContext())
    assert len(idea.title) <= 80 and idea.title.startswith("How quarterly estimated")
    assert idea.summary == "A short explainer."
    assert idea.summary not in idea.title
    (call,) = fake.calls
    assert call.purpose == "idea"
    assert "at most 80 characters" in call.messages[0]["content"]


# -- NebiusGenerator: the summary reaches the generation prompt -----------------------


async def test_generation_prompt_receives_idea_summary(settings):
    bid = uuid4()
    cap = _capture(bid)
    idea = IdeaOut(
        id=uuid4(),
        business_id=bid,
        status="new",
        title="Quarterly taxes explained",
        summary="SUMMARY-MARKER: why the June date matters",
        captures=[cap],
        created_at=NOW,
        updated_at=NOW,
    )
    profile = BusinessProfileOut(
        id=uuid4(), business_id=bid, created_at=NOW, updated_at=NOW, name="ContaBu"
    )
    fake = FakeNebiusClient([{"post_text": "t", "claims": []}])
    gen = NebiusGenerator(fake, settings, business_id=bid)
    await gen.generate(idea, [cap], profile, GenerationMemory(), PACK.network("linkedin"), PACK)
    prompt = fake.calls[0].messages[0]["content"]
    assert "Quarterly taxes explained" in prompt
    assert "SUMMARY-MARKER: why the June date matters" in prompt


# -- database-backed flows ------------------------------------------------------------


async def _wipe(session, business_id):
    await session.execute(delete(ContentPost).where(ContentPost.business_id == business_id))
    await session.execute(delete(Business).where(Business.id == business_id))
    await session.commit()


@pytest.fixture
async def env(session_factory):
    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services", BusinessProfileInput(name="Followup Co")
        )
        cap = await repo.add_capture(business.id, CaptureInput(content="Q2 due 15"))
        idea = await repo.add_idea(
            business.id,
            IdeaInput(title="Quarterly taxes", summary="Why June 15 matters", capture_ids=(cap.id,)),
        )
        yield repo, business.id, cap.id, idea.id, session_factory
    async with session_factory() as cleanup:
        await _wipe(cleanup, business.id)


@pytest.mark.integration
async def test_submit_capture_stores_title_and_summary_separately(env):
    repo, bid, *_ = env
    gen = FakeIdeaGenerator([IdeaConcept(title="T" * 120, summary="Separate summary.")])
    out = await submit_capture(
        CaptureDeps(repo, FakeClassifier(default=Classification.BUSINESS_RELEVANT), gen),
        bid,
        "Some business research",
    )
    assert out.idea is not None
    assert len(out.idea.title) == 80
    assert out.idea.summary == "Separate summary."
    stored = await repo.get_idea(bid, out.idea.id)
    assert (stored.title, stored.summary) == (out.idea.title, "Separate summary.")


@pytest.mark.integration
async def test_idea_summary_reaches_the_generator(env):
    repo, bid, cap, idea_id, _ = env
    gen = FakeGenerator.with_sources("Fine post.", [cap])
    await generate_content(
        GenerationDeps(repo, gen, FakeLLMReviewer(), PACK), bid, idea_id, "linkedin"
    )
    assert gen.calls[0].idea.title == "Quarterly taxes"
    assert gen.calls[0].idea.summary == "Why June 15 matters"


@pytest.mark.integration
async def test_failed_checks_are_structured_and_recomputed_on_edit(env):
    repo, bid, cap, idea_id, _ = env
    gen = FakeGenerator.with_sources("Pay 999 and 40 now.", [cap])  # claim text has neither
    res = await generate_content(
        GenerationDeps(repo, gen, FakeLLMReviewer(), PACK), bid, idea_id, "x"
    )
    post = res.post
    assert post.deterministic_compliant is False
    assert [(f.check, f.data) for f in post.failed_checks] == [
        ("number_coverage", {"numbers": ["999", "40"]})
    ]
    deps = EditDeps(repo, FakeLLMReviewer(), PACK)

    # Over the X limit: a different failed check with the numbers needed to explain it.
    too_long = await edit_post(deps, bid, post.id, "a" * 300)
    assert [f.check for f in too_long.failed_checks] == ["length_limit"]

    fixed = await edit_post(deps, bid, post.id, "Short and sourced.")
    assert fixed.deterministic_compliant is True
    assert fixed.failed_checks == []

    again = await repo.get_post(bid, post.id)
    assert again.failed_checks == []


@pytest.mark.integration
async def test_length_limit_failed_check_carries_the_numbers(env):
    repo, bid, cap, idea_id, _ = env
    gen = FakeGenerator.with_sources("a" * 300, [cap])
    res = await generate_content(
        GenerationDeps(repo, gen, FakeLLMReviewer(), PACK), bid, idea_id, "x"
    )
    (failed,) = res.post.failed_checks
    assert failed.check == "length_limit"
    assert failed.data == {"length": 300, "max_length": 280, "network": "X"}


@pytest.mark.integration
async def test_refused_approval_is_plain_language(env):
    repo, bid, cap, idea_id, _ = env
    gen = FakeGenerator.with_sources("Pay 999 now.", [cap])
    res = await generate_content(
        GenerationDeps(repo, gen, FakeLLMReviewer(), PACK), bid, idea_id, "linkedin"
    )
    with pytest.raises(InvalidTransitionError) as err:
        await approve_post(repo, bid, res.post.id)
    message = str(err.value)
    assert "999" in message
    assert "number_coverage" not in message and "length_limit" not in message
    assert not UUID_RE.search(message)


# -- networks endpoint ----------------------------------------------------------------


@pytest.mark.integration
async def test_networks_endpoint_returns_the_style_pack_networks(env):
    _, bid, _, _, session_factory = env
    app = create_app(session_factory)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        res = await client.get(f"/api/businesses/{bid}/networks")
        assert res.status_code == 200
        body = {n["slug"]: n for n in res.json()}
        assert {k: (v["display_name"], v["max_length"]) for k, v in body.items()} == {
            "x": ("X", 280),
            "linkedin": ("LinkedIn", 3000),
        }
        assert body["x"]["text_param"] == "text" and body["linkedin"]["text_param"] == ""
        missing = await client.get(f"/api/businesses/{uuid4()}/networks")
        assert missing.status_code == 404


@pytest.mark.integration
async def test_idea_and_post_api_shapes(env):
    """The API exposes title/summary on ideas and failed_checks on posts."""
    _, bid, cap, idea_id, session_factory = env
    app = create_app(
        session_factory,
        component_factory=_fake_components(cap),
    )
    transport = httpx.ASGITransport(app=app)
    token = await issue_token(session_factory, bid, "pwa")
    async with httpx.AsyncClient(
        transport=transport, base_url="http://t", headers=bearer(token)
    ) as client:
        ideas = (await client.get(f"/api/businesses/{bid}/ideas?status=new")).json()
        assert ideas[0]["title"] == "Quarterly taxes"
        assert ideas[0]["summary"] == "Why June 15 matters"
        assert "concept" not in ideas[0]
        gen = await client.post(
            f"/api/businesses/{bid}/ideas/{idea_id}/generate", json={"network": "linkedin"}
        )
        assert gen.status_code == 200, gen.text
        post = gen.json()
        assert post["deterministic_compliant"] is False
        assert post["failed_checks"][0]["check"] == "number_coverage"
        assert post["failed_checks"][0]["data"] == {"numbers": ["999"]}
        refused = await client.post(f"/api/businesses/{bid}/posts/{post['id']}/approve")
        assert refused.status_code == 409
        assert "number_coverage" not in refused.json()["detail"]


def _fake_components(cap_id):
    from contentbu.api.deps import Components

    async def factory(repo, business_id, style_pack):
        return Components(
            classifier=FakeClassifier(default=Classification.BUSINESS_RELEVANT),
            idea_generator=FakeIdeaGenerator(),
            generator=FakeGenerator.with_sources("Pay 999 now.", [cap_id]),
            llm_reviewer=FakeLLMReviewer(),
        )

    return factory
