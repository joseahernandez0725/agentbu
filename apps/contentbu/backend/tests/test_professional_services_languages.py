"""Post languages for the professional-services pack (English and Spanish).

ContaBu is the business; every business in this file is fictional or ContaBu's own shipped profile. Nebius is never
called (``FakeNebiusClient`` and the other fakes). The prompts are checked as text; the post flow runs on the test
database.
"""

from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import delete

from contentbu.components import FakeGenerator, FakeLLMReviewer, FakeNebiusClient, NebiusGenerator
from contentbu.components.generator import multi_language_schema
from contentbu.components.fakes import canned_post
from repo_paths import INDUSTRIES
from agentbu.config import Settings
from agentbu.models import Business
from contentbu.models import ContentPost
from agentbu.repository import BusinessProfileInput, CaptureInput
from contentbu.repository import IdeaInput, ContentRepository
from agentbu.schemas import BusinessProfileOut, CaptureOut
from contentbu.schemas import (
    GenerationMemory,
    IdeaOut,
    OwnerEditMemory,
    RawPost,
)
from agentbu.seed import read_seed_file
from contentbu.services import EditDeps, GenerationDeps, edit_post, generate_content
from contentbu.postcheck import run_post_checks
from agentbu.style.capabilities import pack_required_lines, resolve_post_languages
from contentbu.pack import load_style_pack
from agentbu.schemas import RetainedClaim

PACK = load_style_pack("professional-services")
CONSTRUCTION = load_style_pack("construction")
NOW = dt.datetime(2026, 11, 10, tzinfo=dt.UTC)

EN = "Quarterly estimated taxes are due on 15 April. Check your own case with a tax professional."
ES = "Los impuestos estimados trimestrales vencen el 15 de abril. Revise su caso con un profesional de impuestos."


# -- the pack ---------------------------------------------------------------------------------------------------------
def test_the_pack_supports_english_and_spanish_and_writes_english_by_default():
    assert PACK.languages == ("en", "es")
    assert resolve_post_languages(PACK, None, []) == ("en",)
    assert resolve_post_languages(PACK, ["es", "en"], []) == ("es", "en")
    assert resolve_post_languages(PACK, None, ["es"]) == ("es",)


def test_contabu_keeps_english_as_its_default_and_needs_no_license_line():
    seed = read_seed_file("professional-services", "contabu", INDUSTRIES)
    assert seed.profile.default_languages == [] and seed.profile.owner_language == "en"
    assert resolve_post_languages(PACK, None, seed.profile.default_languages) == ("en",)
    assert pack_required_lines(PACK, seed.profile.rule_data) == ()


def test_both_hard_rules_say_they_apply_in_every_language():
    rules = " ".join(PACK.hard_rules).lower()
    assert "personalized tax advice" in rules and "every language" in rules
    assert "every number cites its source" in rules and "same numbers" in rules
    advice = PACK.advisory_rules[0].prompt_instruction
    assert "every language" in advice and "debe deducir" in advice


# -- the generation prompt ----------------------------------------------------------------------------------------------
def _render(languages, *, required_lines=(), owner_language="en", pack=PACK, **kw):
    ctx = dict(
        business_name="ContaBu", description="desc", audience=["bookkeepers"],
        voice_samples=["Mándalo junto, una vez al mes. Tu contador lo agradece."],
        owner_edits=[], rejected_ideas=[], idea_title="Quarterly taxes", idea_summary="s",
        captures=[{"id": "cap-1", "content": "Due 15 April", "source_url": "https://irs.gov", "source_title": "IRS",
                   "origin_app": "", "verified": True, "kind": "research"}],
        today="Sunday, November 8, 2026", network_name="LinkedIn", max_length=3000, hard_rules=["HARD-RULE"],
        languages=list(languages), required_lines=list(required_lines), owner_language=owner_language,
    )
    ctx.update(kw)
    return pack.generation_prompt.render(**ctx)


def test_a_two_language_prompt_names_the_languages_in_order_and_asks_for_one_text_each():
    prompt = _render(["en", "es"])
    assert "write the post in English and Spanish, in that order, with the same facts and the same numbers" in prompt
    assert '"texts": {"en": "...", "es": "..."}' in prompt
    assert _render(["es", "en"]).count("Spanish and English, in that order") == 1


def test_the_spanish_instructions_ask_for_latin_american_spanish_usted_and_a_translated_call_to_action():
    prompt = _render(["en", "es"])
    assert "Latin American Spanish as spoken in the United States" in prompt
    assert "usted throughout" in prompt and "never as tú or vos" in prompt and "never mix" in prompt
    assert "even when the owner's posts above use tú" in prompt  # ContaBu's own Spanish voice sample uses tú
    assert "call to action" in prompt and "Talk to your bookkeeper" in prompt


def test_only_the_languages_of_the_post_get_their_instructions():
    english = _render(["en"])
    assert "write the post only in English" in english
    assert "usted" not in english and "Latin American" not in english
    spanish = _render(["es"])
    assert "write the post only in Spanish" in spanish
    assert "usted throughout" in spanish and "Latin American Spanish" in spanish


def test_every_language_branch_asks_for_real_line_breaks_between_paragraphs_and_before_bullets():
    for languages in (["en"], ["es"], ["en", "es"]):
        prompt = _render(languages)
        assert "real line breaks: a blank line between paragraphs and a new line before each bullet" in prompt
        assert "Never put bullets on one line separated by spaces" in prompt


def test_the_hard_rules_and_the_number_rule_apply_to_every_language():
    prompt = _render(["en", "es"])
    assert "HARD-RULE" in prompt
    assert "apply to every text, in every language" in prompt and "gives no personalized tax advice either" in prompt
    assert "Do not add any number, date or amount that is not present in the text of one of your claims" in prompt
    assert "must be at most 3000 characters" in prompt


def test_a_required_line_is_demanded_in_every_text_and_absent_when_there_is_none():
    assert "End every text with this line" not in _render(["en", "es"])
    with_line = _render(["en", "es"], required_lines=["Reg. #123"])
    assert "End every text with this line, exactly as written" in with_line and "Reg. #123" in with_line
    assert "including the line above" in with_line and "(the line above is the only exception)" in with_line


def test_the_owner_language_and_the_edits_per_language_reach_the_prompt():
    es = _render(["en", "es"], owner_language="es", owner_edits=[
        {"original": "O-EN", "edited": "E-EN", "language": "en"},
        {"original": "O-ES", "edited": "E-ES", "language": "es"},
        {"original": "O-FR", "edited": "E-FR", "language": "fr"},
    ])
    assert "The owner reads Spanish." in es and "The owner reads English." in _render(["en"])
    assert "[en]\nBefore: O-EN\nAfter: E-EN" in es and "[es]\nBefore: O-ES\nAfter: E-ES" in es
    assert "O-FR" not in es  # an edit in a language this post does not have is left out


# -- the construction prompt: one form of address -----------------------------------------------------------------------
def test_the_construction_prompt_asks_for_usted_throughout_and_only_for_a_spanish_post():
    kw = dict(pack=CONSTRUCTION, business_facts={})
    ctx_caps = [{"id": "c", "content": "x", "source_url": "", "source_title": "", "origin_app": "", "verified": True,
                 "kind": "research", "media_type": "", "owner_note": "", "photo_description": "", "own": True}]
    both = _render(["en", "es"], captures=ctx_caps, **kw)
    assert "use usted throughout" in both and "never tú or vos" in both and "never mix the two forms" in both
    assert "use usted throughout" in _render(["es"], captures=ctx_caps, **kw)
    assert "usted" not in _render(["en"], captures=ctx_caps, **kw)


# -- idea and review prompts ------------------------------------------------------------------------------------------------
_RULE = PACK.advisory_rules[0]


def test_the_review_prompt_covers_every_language_and_answers_in_the_owners_language():
    es = PACK.review_prompt.render(post_text=f"{EN}\n\n{ES}", advisory_rules=[_RULE], owner_language="es")
    en = PACK.review_prompt.render(post_text=EN, advisory_rules=[_RULE], owner_language="en")
    assert "apply each rule to every language" in es and ES in es
    assert ", written in Spanish" in es and "written in Spanish" not in en
    assert _RULE.slug in es


def test_the_idea_prompt_for_a_spanish_owner_asks_for_spanish_in_usted():
    base = dict(
        business_name="ContaBu", topics=["taxes"], audience=["a"], rejected_ideas=[], today="Sunday", kind="research",
        avoid_numbers=[], captures=[{"id": "c", "content": "x", "source_url": "", "source_title": "", "origin_app": "",
                                     "captured_at": "2026-11-10"}],
    )
    es = PACK.idea_prompt.render(owner_language="es", **base)
    assert "write the title and the summary in Spanish" in es and "usted" in es
    assert "in Spanish" not in PACK.idea_prompt.render(owner_language="en", **base)
    assert "in Spanish" not in PACK.idea_prompt.render(**base)  # optional, as in construction


# -- NebiusGenerator with ContaBu's own profile --------------------------------------------------------------------------
@pytest.fixture
def nebius_settings() -> Settings:
    return Settings(_env_file=None, DATABASE_URL="postgresql+asyncpg://u:p@h/db", NEBIUS_API_KEY="k")


async def _generate_with_contabu(nebius_settings, answer, **kw):
    seed = read_seed_file("professional-services", "contabu", INDUSTRIES)
    bid = uuid4()
    fields = seed.profile.model_dump()
    profile = BusinessProfileOut(id=uuid4(), business_id=bid, created_at=NOW, updated_at=NOW, **fields)
    cap = CaptureOut(id=uuid4(), business_id=bid, source_type="manual", content="Due 15 April",
                     classification="business_relevant", created_at=NOW)
    idea = IdeaOut(id=uuid4(), business_id=bid, status="new", title="Quarterly taxes", captures=[cap],
                   created_at=NOW, updated_at=NOW)
    memory = GenerationMemory(owner_edits=[OwnerEditMemory(previous_text="a", new_text="b", language="es")])
    fake = FakeNebiusClient([answer])
    raw = await NebiusGenerator(fake, nebius_settings, business_id=bid).generate(
        idea, [cap], profile, memory, PACK.network("linkedin"), PACK, **kw
    )
    (call,) = fake.calls
    return call, raw


async def test_contabu_writes_one_english_text_unless_asked(nebius_settings):
    call, raw = await _generate_with_contabu(nebius_settings, {"post_text": EN, "claims": []})
    prompt = call.messages[0]["content"]
    assert "write the post only in English" in prompt and "usted" not in prompt
    assert call.response_schema == multi_language_schema(("en",)) and raw.post_text == EN


async def test_contabu_asked_for_both_languages_gets_the_two_text_schema_and_the_spanish_rules(nebius_settings):
    answer = {"texts": {"en": EN, "es": ES}, "claims": []}
    call, raw = await _generate_with_contabu(nebius_settings, answer, languages=["en", "es"])
    prompt = call.messages[0]["content"]
    assert call.response_schema == multi_language_schema(("en", "es"))
    assert "Spanish" in prompt and "usted throughout" in prompt
    assert "Mándalo junto" in prompt  # the owner's tú voice sample is still shown as tone
    assert "[es]\nBefore: a\nAfter: b" in prompt  # edits are shown under their language
    assert "End every text with this line" not in prompt  # ContaBu has no required line
    assert raw.texts == {"en": EN, "es": ES}


# -- a two-language ContaBu post, through the pipeline -----------------------------------------------------------------------
async def _wipe(session_factory, business_id):
    async with session_factory() as s:
        await s.execute(delete(ContentPost).where(ContentPost.business_id == business_id))
        await s.execute(delete(Business).where(Business.id == business_id))
        await s.commit()


@pytest.fixture
async def env(session_factory):
    """A fictional professional-services business with one verified capture and one idea."""
    async with session_factory() as session:
        repo = ContentRepository(session)
        business, _, _ = await repo.upsert_business_profile(
            "professional-services",
            BusinessProfileInput(name=f"Languages Co {uuid4().hex[:8]}", topics=("taxes",), audience=("owners",)),
        )
        cap = await repo.add_capture(
            business.id,
            CaptureInput(content="Estimated taxes are due on 15 April.", source_url="https://www.irs.gov/x"),
        )
        idea = await repo.add_idea(business.id, IdeaInput(title="Quarterly taxes", capture_ids=(cap.id,)))
        yield repo, business.id, cap.id, idea.id
    await _wipe(session_factory, business.id)


def _raw(cap_id, en, es):
    """A two-language answer whose one claim states the 15 April date, cited to the verified capture."""
    claim = canned_post("", [cap_id]).claims[0].model_copy(update={"text": "Estimated taxes are due on 15 April."})
    return RawPost(texts={"en": en, "es": es}, claims=[claim])


def _gen(cap_id, en=EN, es=ES):
    return FakeGenerator(default=_raw(cap_id, en, es))


async def _run(repo, bid, idea_id, generator, network="linkedin", languages=None):
    return await generate_content(
        GenerationDeps(repo, generator, FakeLLMReviewer(), PACK), bid, idea_id, network, languages
    )


@pytest.mark.integration
async def test_a_two_language_contabu_post_is_stored_in_order_and_compliant(env):
    repo, bid, cap_id, idea_id = env
    gen = FakeGenerator(default=_raw(cap_id, EN, ES))
    post = (await _run(repo, bid, idea_id, gen, languages=["en", "es"])).post
    assert list(post.texts) == ["en", "es"] and post.post_text == EN
    assert post.caption == f"{EN}\n\n{ES}"
    assert post.deterministic_compliant, post.non_compliance_reason
    assert [t["language"] for t in (await repo.get_post(bid, post.id)).texts] == ["en", "es"]
    assert gen.calls[0].languages == ("en", "es")


@pytest.mark.integration
async def test_without_a_choice_a_business_with_no_default_gets_one_english_text(env):
    repo, bid, cap_id, idea_id = env
    gen = _gen(cap_id)
    post = (await _run(repo, bid, idea_id, gen)).post
    assert gen.calls[0].languages == ("en",) and post.texts == {"en": EN} and post.caption == EN
    assert post.deterministic_compliant, post.non_compliance_reason


@pytest.mark.integration
async def test_the_owner_default_decides_when_it_names_spanish(env):
    repo, bid, cap_id, idea_id = env
    await repo.update_profile(
        bid, BusinessProfileInput(name="Languages Co", topics=("taxes",), default_languages=("es", "en"))
    )
    gen = _gen(cap_id)
    post = (await _run(repo, bid, idea_id, gen)).post
    assert gen.calls[0].languages == ("es", "en")
    assert list(post.texts) == ["es", "en"] and post.post_text == ES and post.deterministic_compliant


@pytest.mark.integration
async def test_a_number_in_the_spanish_text_that_no_claim_supports_blocks_the_post(env):
    repo, bid, cap_id, idea_id = env
    raw = _raw(cap_id, EN, ES.replace("15 de abril", "20 de abril"))
    post = (await _run(repo, bid, idea_id, FakeGenerator(default=raw), languages=["en", "es"])).post
    failure = next(f for f in post.failed_checks if f.check == "number_coverage")
    assert failure.data["numbers"] == ["20"]
    assert not post.deterministic_compliant


@pytest.mark.integration
async def test_the_x_limit_counts_both_languages_together(env):
    repo, bid, cap_id, idea_id = env
    en, es = "e" * 150, "s" * 150  # each fits 280, together they do not
    post = (await _run(repo, bid, idea_id, _gen(cap_id, en, es), network="x", languages=["en", "es"])).post
    failure = next(f for f in post.failed_checks if f.check == "length_limit")
    assert failure.data["parts"] == {"en": 150, "es": 150} and failure.data["max_length"] == 280
    assert failure.data["length"] == 302
    one = (await _run(repo, bid, (await repo.add_idea(bid, IdeaInput(title="Two", capture_ids=(cap_id,)))).id,
                      _gen(cap_id, en, es), network="x", languages=["en"])).post
    assert one.deterministic_compliant and one.texts == {"en": en}


@pytest.mark.integration
async def test_editing_the_spanish_text_keeps_the_english_and_the_next_post_gets_the_edit(env):
    repo, bid, cap_id, idea_id = env
    gen = _gen(cap_id)
    post = (await _run(repo, bid, idea_id, gen, languages=["en", "es"])).post
    new_es = "Los impuestos estimados vencen el 15 de abril. Consulte a su contador."
    out = await edit_post(EditDeps(repo, FakeLLMReviewer(), PACK), bid, post.id, {"es": new_es})
    assert out.texts == {"en": EN, "es": new_es} and out.post_text == EN
    assert [(e.language, e.previous_text, e.new_text) for e in await repo.list_owner_edits(bid, post.id)] == [
        ("es", ES, new_es)
    ]
    idea2 = await repo.add_idea(bid, IdeaInput(title="Another", capture_ids=(cap_id,)))
    await _run(repo, bid, idea2.id, gen, languages=["en", "es"])
    assert [(e.language, e.new_text) for e in gen.calls[-1].memory.owner_edits] == [("es", new_es)]


@pytest.mark.integration
async def test_the_reviewer_sees_both_languages_and_the_owners_language(env):
    repo, bid, cap_id, idea_id = env
    reviewer = FakeLLMReviewer()
    await generate_content(
        GenerationDeps(repo, _gen(cap_id), reviewer, PACK), bid, idea_id, "linkedin", ["en", "es"]
    )
    (seen, pack), = reviewer.calls
    assert seen == f"{EN}\n\n{ES}" and pack is PACK


# -- property: the number rule holds in every language of the post ---------------------------------------------------------------
@settings(max_examples=100, deadline=None)
@given(
    languages=st.lists(st.sampled_from(["en", "es"]), min_size=1, max_size=2, unique=True),
    where=st.sampled_from(["en", "es"]),
    number=st.integers(min_value=10, max_value=9999),
    supported=st.booleans(),
)
def test_a_number_in_any_language_needs_a_verified_claim(languages, where, number, supported):
    # Feature: professional-services languages, Property: numbers hold in both languages
    texts = {lang: "Sin cifras." if lang == "es" else "No figures." for lang in languages}
    if where not in texts:
        return
    texts[where] = f"{texts[where]} Total {number}."
    claims = [RetainedClaim(text=f"The total is {number}.", source_capture_id=uuid4())] if supported else []
    report = run_post_checks(PACK, {}, texts, claims, PACK.network("linkedin"))
    assert report.compliant == supported
