"""A post with a blank text never passes: not from the model, and not from any other way into the database.

Nebius is never called. The pure functions run on hypothesis inputs; the pipeline runs on the test database.
"""
from __future__ import annotations

from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import delete

from contentbu.components import FakeGenerator, FakeLLMReviewer
from contentbu.components.fakes import canned_post
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import IdeaInput, ContentRepository
from agentbu.schemas import RetainedClaim
from contentbu.schemas import RawPost
from contentbu.services import GenerationDeps, generate_content
from contentbu.postcheck import run_post_checks
from contentbu.services.texts import GeneratorOutputError, normalize_raw_post
from contentbu.pack import load_style_pack

PACKS = {slug: load_style_pack(slug) for slug in ("professional-services", "construction")}
LANGUAGES = ("en", "es")

# Texts the model might return: real, empty, whitespace-only (spaces, tabs, newlines, a no-break space).
text_st = st.one_of(
    st.sampled_from(["", " ", "  \n ", "\t", "\u00a0", "\n\n"]),
    st.text(max_size=30),
    st.just("A real sentence."),
)
raw_st = st.builds(
    lambda post_text, texts: RawPost(post_text=post_text, texts=texts, claims=[]),
    post_text=text_st,
    texts=st.dictionaries(st.sampled_from(LANGUAGES), text_st, max_size=2),
)
languages_st = st.lists(st.sampled_from(LANGUAGES), min_size=1, max_size=2, unique=True).map(tuple)


# -- property: whatever the model answers, no blank text comes out of normalize_raw_post ------------------------------------
@settings(max_examples=300, deadline=None)
@given(raw=raw_st, languages=languages_st)
def test_normalize_raw_post_never_returns_a_blank_text(raw, languages):
    # Feature: blank posts, Property: no accepted answer has a blank text in a requested language
    try:
        texts = normalize_raw_post(raw, languages)
    except GeneratorOutputError:
        return
    assert tuple(texts) == languages
    assert all(text.strip() for text in texts.values())


# -- property: the generic check fails any post with a blank text, in every pack --------------------------------------------
@settings(max_examples=300, deadline=None)
@given(
    pack_slug=st.sampled_from(sorted(PACKS)),
    texts=st.dictionaries(st.sampled_from(LANGUAGES), text_st, max_size=2),
)
def test_a_post_with_an_empty_or_blank_text_in_any_language_is_never_compliant(pack_slug, texts):
    # Feature: blank posts, Property: the deterministic report fails on a blank text, whatever else passes
    pack = PACKS[pack_slug]
    report = run_post_checks(pack, {}, texts, [], pack.network("linkedin" if pack_slug == "professional-services" else "instagram"))
    if not texts or any(not t.strip() for t in texts.values()):
        assert not report.compliant
        assert any(f.check_slug == "non_empty_text" for f in report.failures)


def test_a_real_text_passes_the_blank_check_and_the_failure_names_the_language():
    pack = PACKS["professional-services"]
    network = pack.network("linkedin")
    ok = run_post_checks(pack, {}, {"en": "Hello."}, [], network)
    assert all(f.check_slug != "non_empty_text" for f in ok.failures)
    bad = run_post_checks(pack, {}, {"en": "Hello.", "es": "  "}, [], network)
    (failure,) = [f for f in bad.failures if f.check_slug == "non_empty_text"]
    assert failure.data["languages"] == ["es"] and "es" in (failure.reason or "")


# -- pipeline: a blank answer is an unusable answer and nothing is stored ---------------------------------------------------
@pytest.fixture
async def env(session_factory):
    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(name=f"Blank Co {uuid4().hex[:8]}", topics=("taxes",), audience=("owners",)),
        )
        cap = await repo.add_capture(
            business.id, CaptureInput(content="Estimated taxes are due on 15 April.", source_url="https://www.irs.gov/x")
        )
        idea = await repo.add_idea(business.id, IdeaInput(title="Quarterly taxes", capture_ids=(cap.id,)))
        yield repo, business.id, cap.id, idea.id
    async with session_factory() as s:
        await s.execute(delete(ContentPost).where(ContentPost.business_id == business.id))
        await s.execute(delete(Business).where(Business.id == business.id))
        await s.commit()


@pytest.mark.integration
@pytest.mark.parametrize(
    ("answer", "languages"),
    [
        ({"post_text": "", "texts": {"en": ""}}, ["en"]),  # the real bug: one language, empty text
        ({"post_text": "", "texts": {}}, ["en"]),
        ({"post_text": "   ", "texts": {"en": " \n "}}, ["en"]),
        ({"post_text": "", "texts": {"en": "Fine.", "es": ""}}, ["en", "es"]),
        ({"post_text": "", "texts": {"es": "\t"}}, ["es"]),
    ],
)
async def test_a_blank_answer_stores_nothing_and_raises_the_unusable_answer_error(env, answer, languages):
    repo, bid, cap_id, idea_id = env
    claim = canned_post("", [cap_id]).claims[0]
    gen = FakeGenerator(default=RawPost(claims=[claim], **answer))
    deps = GenerationDeps(repo, gen, FakeLLMReviewer(), PACKS["professional-services"])
    with pytest.raises(GeneratorOutputError):
        await generate_content(deps, bid, idea_id, "linkedin", languages)
    assert await repo.list_posts(bid) == []
    assert (await repo.get_idea(bid, idea_id)).status == "new"  # the idea stays usable for a retry
