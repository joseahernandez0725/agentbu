"""Honesty fix after a real call: research turned into work the owner did.

A claim that speaks as the owner (first-person words, supplied by the pack per language) must cite the owner's own
material (a photo with its note, or a manual capture with no source link), never research. Pure checks plus the
database flow with fakes; the business is fictional (``Photo Test Contractor``, license ``0000000``).
"""
from __future__ import annotations

from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from photo_support import make_image, temp_construction_business

from agentbu.checks import OwnVoiceCheck
from contentbu.components import FakeGenerator, FakeLLMReviewer
from agentbu.origin import SourceLink, is_own_material
from agentbu.repository import CaptureInput
from contentbu.repository import IdeaInput
from agentbu.schemas import RetainedClaim
from contentbu.schemas import RawClaim, RawPost
from contentbu.services import (
    EditDeps,
    GenerationDeps,
    InvalidTransitionError,
    approve_post,
    edit_post,
    generate_content,
)
from contentbu.postcheck import run_post_checks
from contentbu.services.sources import SourceDeps, add_sources
from agentbu.style.capabilities import pack_first_person_words
from contentbu.pack import load_style_pack
from agentbu.style.types import CheckContext, Network

PACK = load_style_pack("construction")
PS_PACK = load_style_pack("professional-services")
WORDS = pack_first_person_words(PACK)
LINE = "CSLB Lic. #0000000"
NET = Network("n", 5000, "Net")
CTX = CheckContext({"en": "x", "es": "x"}, ("en", "es"), (), None, (), WORDS)
SOURCE = ({"url": "https://example.com/walls", "title": "Walls"},)
ADVICE = "A wall on a slope needs drainage behind it."
OWNED = "We used a gravel backfill and a perforated drain pipe at the base to relieve water pressure."


def _claim(text: str, own: bool) -> RetainedClaim:
    return RetainedClaim(text=text, source_capture_id=uuid4(), own_material=own)


# -- the rule of ownership -------------------------------------------------------------------------------------------
def test_what_counts_as_the_owners_own_material():
    assert is_own_material("photo", "manual", True)  # a photo is always the owner's
    assert is_own_material("", "manual", False)  # a note with no link
    assert not is_own_material("", "manual", True)  # a note that carries a link is research
    assert not is_own_material("", "mcp", False)  # a chat answer
    assert not is_own_material("", "extension", False)  # a page


# -- the check, pure -------------------------------------------------------------------------------------------------
def test_the_real_sentence_is_refused_and_named_when_it_cites_research():
    result = OwnVoiceCheck().check("", [_claim(OWNED, own=False)], NET, CTX)
    assert not result.passed
    assert OWNED in result.reason and result.data["claims"][0]["text"] == OWNED


def test_the_same_sentence_citing_the_owners_capture_passes():
    assert OwnVoiceCheck().check("", [_claim(OWNED, own=True)], NET, CTX).passed


def test_general_advice_from_research_passes():
    assert OwnVoiceCheck().check("", [_claim(ADVICE, own=False)], NET, CTX).passed


@pytest.mark.parametrize(
    "sentence",
    ["Usamos grava y un tubo perforado.", "Nuestro muro lleva drenaje.", "Instalamos un drenaje al pie.", "Our crew did it.",
     "WE poured it.", "Hicimos el muro.", "We're finishing a wall.", "That one is mine."],
)
def test_first_person_wording_in_either_language_is_caught(sentence):
    assert not OwnVoiceCheck().check("", [_claim(sentence, own=False)], NET, CTX).passed


@pytest.mark.parametrize(
    "sentence",
    ["The weekend sun dries concrete faster.", "A user guide helps.", "Use a gravel backfill.", "Usa grava limpia.",
     "Un muro necesita drenaje.", "Nuevos permisos aplican.", "Without drainage, water builds up."],
)
def test_whole_words_only(sentence):
    assert OwnVoiceCheck().check("", [_claim(sentence, own=False)], NET, CTX).passed


def test_a_pack_with_no_words_is_not_affected():
    bare = CheckContext({"en": "x"}, ("en",), ())
    assert OwnVoiceCheck().check("", [_claim(OWNED, own=False)], NET, bare).passed
    assert OwnVoiceCheck().check("", [_claim(OWNED, own=False)], NET).passed  # no context at all
    assert pack_first_person_words(PS_PACK) == {}
    report = run_post_checks(PS_PACK, {}, {"en": "We did it."}, [_claim("We did it.", own=False)], PS_PACK.network("linkedin"))
    assert report.compliant


def test_only_the_languages_of_the_post_apply():
    english_only = CheckContext({"en": "x"}, ("en",), (), None, (), WORDS)
    assert OwnVoiceCheck().check("", [_claim("Usamos grava.", own=False)], NET, english_only).passed
    assert not OwnVoiceCheck().check("", [_claim("We used gravel.", own=False)], NET, english_only).passed


# Feature: construction, Property K10: Research is never the owner's own work
# **Validates: the honesty rule found in a real call**
_FIRST = st.sampled_from(sorted({w for ws in WORDS.values() for w in ws}))
_NEUTRAL = st.sampled_from(["A wall", "needs drainage", "behind it.", "Gravel", "helps water leave", "Un muro", "lleva drenaje"])


@st.composite
def _claims(draw):
    out = []
    for _ in range(draw(st.integers(0, 6))):
        parts = [draw(_NEUTRAL) for _ in range(draw(st.integers(1, 3)))]
        first = draw(st.booleans())
        if first:
            parts.insert(draw(st.integers(0, len(parts))), draw(_FIRST))
        out.append((" ".join(parts), first, draw(st.booleans())))  # text, speaks as owner, cites own material
    return out


@settings(max_examples=300)
@given(specs=_claims())
def test_k10_a_claim_that_speaks_as_the_owner_passes_only_on_the_owners_own_material(specs):
    claims = [_claim(text, own) for text, _first, own in specs]
    result = OwnVoiceCheck().check("", claims, NET, CTX)
    offenders = [text for text, first, own in specs if first and not own]
    assert result.passed == (not offenders)
    if offenders:
        assert [c["text"] for c in result.data["claims"]] == offenders  # every offending sentence, in order
        assert all(text in result.reason for text in offenders)
    # The pack declares it, so the pipeline runs it.
    report = run_post_checks(PACK, {"license_line": "off"}, {"en": "x", "es": "x"}, claims, PACK.network("facebook"))
    assert ("own_voice" in [f.check_slug for f in report.failures]) == bool(offenders)


# -- the database flow -----------------------------------------------------------------------------------------------
JPEG = make_image("JPEG", exif=False)


def _photo() -> CaptureInput:
    note = "Retaining wall we finished in the hills, poured concrete with a drain at the base."
    return CaptureInput(
        content=f"Owner's note: {note}", media_type="photo", owner_note=note,
        photo_description="A tall concrete retaining wall.", photo_jpeg=JPEG,
    )


def _research() -> CaptureInput:
    return CaptureInput(
        content="Retaining walls on a slope need drainage behind them: a gravel backfill and a perforated drain pipe.",
        source_type="mcp", origin_app="ChatGPT", source_url=SOURCE[0]["url"], source_title="Walls", sources=SOURCE,
    )


def _post(claims_for):
    def build(photo_id, research_id):
        return RawPost(
            texts={"en": f"A wall on a slope needs drainage.\n{LINE}", "es": f"Un muro necesita drenaje.\n{LINE}"},
            claims=claims_for(str(photo_id), str(research_id)),
        )
    return build


async def _generate(repo, bid, idea_id, raw):
    generator = FakeGenerator(default=raw)
    return (await generate_content(GenerationDeps(repo, generator, FakeLLMReviewer(), PACK), bid, idea_id, "instagram")).post


async def _setup(repo, bid):
    photo = await repo.add_capture(bid, _photo())
    research = await repo.add_capture(bid, _research())
    idea = await repo.add_idea(bid, IdeaInput(title="Walls", capture_ids=(photo.id, research.id)))
    return photo, research, idea


async def test_research_presented_as_the_owners_work_blocks_approval(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo, research, idea = await _setup(repo, bid)
        raw = _post(lambda p, r: [RawClaim(text=OWNED, source_capture_id=r)])(photo.id, research.id)
        post = await _generate(repo, bid, idea.id, raw)
        assert not post.deterministic_compliant
        failure = next(f for f in post.failed_checks if f.check == "own_voice")
        assert failure.data["claims"][0]["text"] == OWNED and OWNED in failure.reason
        with pytest.raises(InvalidTransitionError) as exc:
            await approve_post(repo, bid, post.id)
        assert "gravel backfill" in str(exc.value)


async def test_the_same_facts_as_advice_or_citing_the_owners_photo_are_fine(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        photo, research, idea = await _setup(repo, bid)
        raw = _post(lambda p, r: [
            RawClaim(text="We finished a retaining wall with a drain at the base.", source_capture_id=p),
            RawClaim(text="A wall on a slope needs gravel backfill and a perforated drain pipe.", source_capture_id=r),
        ])(photo.id, research.id)
        post = await _generate(repo, bid, idea.id, raw)
        assert post.deterministic_compliant, post.non_compliance_reason
        assert (await approve_post(repo, bid, post.id)).status == "approved"


async def test_an_edit_keeps_the_check_and_a_source_added_to_a_note_turns_it_into_research(session_factory):
    async with temp_construction_business(session_factory) as (repo, _s, bid):
        note = await repo.add_capture(bid, CaptureInput(content="We replaced the shut-off valve in the kitchen."))
        assert note.verified
        idea = await repo.add_idea(bid, IdeaInput(title="Valves", capture_ids=(note.id,)))
        raw = RawPost(
            texts={"en": f"A valve.\n{LINE}", "es": f"Una llave.\n{LINE}"},
            claims=[RawClaim(text="We replaced the shut-off valve.", source_capture_id=str(note.id))],
        )
        post = await _generate(repo, bid, idea.id, raw)
        assert post.deterministic_compliant  # a note with no link is the owner's own text
        # The owner now gives that note a link: it is research from here on, so the sentence no longer stands.
        await add_sources(SourceDeps(repo, PACK), bid, note.id, [SourceLink("https://example.com/valves", "Valves")])
        after = await repo.get_post(bid, post.id)
        assert not after.deterministic_compliant
        assert any(f["check"] == "own_voice" for f in after.failed_checks)
        # Editing the text does not hide it: the claim is still the claim.
        edited = await edit_post(
            EditDeps(repo, FakeLLMReviewer(), PACK), bid, post.id, {"en": f"A valve, edited.\n{LINE}"}
        )
        assert not edited.deterministic_compliant and any(f.check == "own_voice" for f in edited.failed_checks)


# -- the prompts -----------------------------------------------------------------------------------------------------
def _render(captures):
    return PACK.generation_prompt.render(
        business_name="Test Contractor", description="Fictional.", audience=["Homeowners"], voice_samples=["v"],
        owner_edits=[], rejected_ideas=[], idea_title="Walls", idea_summary="s", captures=captures,
        today="Saturday", network_name="Instagram", max_length=2200, hard_rules=[], languages=["en", "es"],
        required_lines=[LINE], owner_language="es", business_facts={},
    )


def _cap(cid, own, kind="research"):
    return {"id": cid, "content": "Some text.", "source_url": "" if own else "https://e.com", "source_title": "",
            "origin_app": "", "verified": True, "kind": kind, "media_type": "", "owner_note": "",
            "photo_description": "", "own": own}


def test_the_prompt_marks_research_and_the_owners_own_text_and_says_research_is_advice():
    prompt = _render([_cap("own-1", True), _cap("res-1", False)])
    assert "[capture own-1] [the owner's own text: the source for what the owner did]" in prompt
    assert "[capture res-1] [research: general knowledge, never something the owner did]" in prompt
    assert "Write them as advice to the reader" in prompt
    assert "never as something the owner did" in prompt
    assert "unless an own capture says so" in prompt


def test_the_prompt_asks_for_latin_american_spanish_a_translated_call_to_action_and_the_owners_words():
    prompt = _render([_cap("c", True)])
    assert "Latin American Spanish as spoken in the United States" in prompt
    assert "call to action" in prompt and "FREE estimate" in prompt
    assert "Prefer the owner's own words" in prompt


def test_the_hard_rules_and_the_review_cover_it_even_without_first_person_words():
    assert any("general advice" in r for r in PACK.hard_rules_for({"license_line": "off"}))
    rule = next(r for r in PACK.advisory_rules if r.slug == "research_not_presented_as_own_work")
    review = PACK.review_prompt.render(post_text="A post.", advisory_rules=[rule], owner_language="en")
    assert "research_not_presented_as_own_work" in review and "in any wording" in review
