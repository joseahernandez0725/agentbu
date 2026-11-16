"""Owner decisions before construction task 3 (pure parts): business facts, the optional license line, and
post languages. The database parts are in ``test_construction_post_flow.py``.

Business data is fictional (``Test Contractor``, license ``0000000``, phone ``(555) 010-0199``). Nebius is a fake.
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from number_oracle import oracle_uncovered, oracle_written
from pydantic import ValidationError

from contentbu.components import FakeNebiusClient, NebiusGenerator
from contentbu.components.generator import multi_language_schema
from contentbu.config import BACKEND_DIR, Settings
from contentbu.profile_rules import find_todo_markers, validate_default_languages, validate_rule_data
from contentbu.schemas import (
    BusinessFacts,
    BusinessProfileOut,
    CaptureOut,
    GenerationMemory,
    IdeaOut,
    ProfileFields,
    RawPost,
    RetainedClaim,
)
from contentbu.seed import SeedError, read_seed_file
from contentbu.services.postcheck import run_post_checks
from contentbu.style import load_style_pack
from contentbu.style.capabilities import (
    InvalidLanguagesError,
    pack_hard_rules,
    pack_required_lines,
    resolve_post_languages,
)
from contentbu.style.types import RuleDataError

PACK = load_style_pack("construction")
PS_PACK = load_style_pack("professional-services")
REPO_APPS = BACKEND_DIR.parent.parent / "apps"
RULE_DATA = {"license_number": "0000000", "license_state": "CA"}
OFF = {"license_line": "off"}
PHONE = "(555) 010-0199"
SITE = "www.example-contractor.test/estimate2"
EMAIL = "hello2@example-contractor.test"
NETWORK = PACK.network("instagram")
NOW = dt.datetime(2026, 11, 14, tzinfo=dt.UTC)


# -- 1. business facts: the schema ---------------------------------------------------------------------


def test_facts_are_optional_and_a_profile_without_them_stays_valid():
    profile = ProfileFields(name="ContaBu")
    assert profile.business_facts.as_dict() == {} and profile.default_languages == []


def test_facts_are_stored_stripped_in_a_fixed_order_and_blank_means_absent():
    facts = BusinessFacts(email=f"  {EMAIL} ", phone=f" {PHONE}", website="   ")
    assert facts.as_dict() == {"phone": PHONE, "email": EMAIL}
    assert list(BusinessFacts(website=SITE, phone=PHONE, email=EMAIL).as_dict()) == ["phone", "website", "email"]


@pytest.mark.parametrize(
    "bad",
    [
        {"address": "1 Fictional Street"},  # there is no street address, and no other unknown key
        {"phone": "555\n0100"},
        {"website": "example .test"},
        {"email": "not-an-email"},
        {"phone": "1" * 41},
    ],
)
def test_facts_refuse_an_address_other_unknown_keys_and_malformed_values(bad):
    with pytest.raises(ValidationError) as info:
        BusinessFacts(**bad)
    # The message names the field and the problem, never the submitted value.
    assert "Street" not in str(info.value.errors(include_input=False))


def test_a_todo_marker_in_a_fact_is_found_like_anywhere_else():
    profile = ProfileFields(name="Test Contractor", business_facts=BusinessFacts(phone="TODO(owner): phone"))
    assert find_todo_markers(profile.model_dump(mode="json")) == ["business_facts.phone"]


# -- 1. business facts: number_coverage ---------------------------------------------------------------


def _numbers_failed(text: str, facts=(), claims=()):
    texts = {"en": text, "es": "Texto."}
    report = run_post_checks(
        PACK, OFF, texts, list(claims), PACK.network("facebook"), tuple(facts)
    )
    failure = next((f for f in report.failures if f.check_slug == "number_coverage"), None)
    return failure.data["numbers"] if failure else []


def test_an_exact_stored_fact_is_ignored_and_any_other_number_still_needs_a_claim():
    text = f"FREE estimate. Call {PHONE} or visit {SITE}. Mail {EMAIL}."
    assert _numbers_failed(text, [PHONE, SITE, EMAIL]) == []
    assert _numbers_failed(text, []) == ["555", "010", "0199", "2"]  # without the facts, the digits are numbers
    # A stored fact covers only itself.
    assert _numbers_failed(f"Call {PHONE}. Save 20% today.", [PHONE]) == ["20%"]
    assert _numbers_failed("Call (555) 010-0198.", [PHONE]) == ["555", "010", "0198"]


def test_a_fact_written_differently_is_not_the_stored_fact():
    # "Written exactly as stored": a reformatted phone is not the stored one, so its digits need a claim.
    assert _numbers_failed("Call 555-010-0199.", [PHONE]) == ["555", "010", "0199"]


def test_a_fact_inside_a_longer_number_is_still_checked():
    assert _numbers_failed("Ref 9555010199 now.", ["555010199"]) == ["9555010199"]
    assert _numbers_failed("Ref 5550101990 now.", ["555010199"]) == ["5550101990"]
    assert _numbers_failed("Ref 555010199 now.", ["555010199"]) == []


def test_a_claim_still_covers_a_number_when_facts_are_present():
    claims = [RetainedClaim(text="The rebate is 20 percent.", source_capture_id=uuid4(), verified=True)]
    assert _numbers_failed(f"Save 20% now. {PHONE}", [PHONE], claims) == []
    assert _numbers_failed(f"Save 30% now. {PHONE}", [PHONE], claims) == ["30%"]
    unverified = [RetainedClaim(text="The rebate is 20 percent.", source_capture_id=uuid4(), verified=False)]
    assert _numbers_failed(f"Save 20% now. {PHONE}", [PHONE], unverified) == ["20%"]


_NUMBER = st.sampled_from(["5", "05", "15%", "2.5", "$1,000", "1,200", "20", "7", "2026", "0199"])
_STORED = st.sampled_from([PHONE, SITE, EMAIL, "(800) 555-0100"])
_SHOWN = st.sampled_from([PHONE, SITE, EMAIL, "(800) 555-0100", "(800) 555-0111", "hello3@example.test"])


@settings(max_examples=300)
@given(
    stored=st.lists(_STORED, max_size=4, unique=True),
    shown=st.lists(_SHOWN, max_size=4),
    others=st.lists(_NUMBER, max_size=4),
    claimed=st.lists(_NUMBER, max_size=3),
)
def test_property_a_number_is_free_only_inside_a_stored_fact_or_when_claimed(stored, shown, others, claimed):
    text = " ".join([f"Call {s}." for s in shown] + [f"About {n}." for n in others])
    claims = [RetainedClaim(text=f"fact {c}", source_capture_id=uuid4(), verified=True) for c in claimed]
    failed = _numbers_failed(text, stored, claims)
    # Independent statement: take the stored facts out of the text, then every written number that is left
    # needs all its digit runs in a claim. (None of these facts occurs inside another piece of text.)
    residue = text
    for fact in stored:
        residue = residue.replace(fact, " ")
    expected = oracle_uncovered(residue, [c.text for c in claims])
    assert set(failed) == expected
    assert failed == [n for n in oracle_written(residue) if n in expected]  # as written, in order


# -- 2. the license line is the owner's choice ----------------------------------------------------------


def test_the_default_is_the_line_and_off_turns_it_off():
    assert pack_required_lines(PACK, RULE_DATA) == ("CSLB Lic. #0000000",)
    assert pack_required_lines(PACK, {**RULE_DATA, "license_line": "on"}) == ("CSLB Lic. #0000000",)
    assert pack_required_lines(PACK, OFF) == ()
    assert pack_required_lines(PACK, {**RULE_DATA, **OFF}) == ()


def test_an_unknown_setting_is_refused_by_name_and_is_not_treated_as_off():
    with pytest.raises(RuleDataError) as info:
        pack_required_lines(PACK, {**RULE_DATA, "license_line": "maybe"})
    assert info.value.field == "license_line"
    assert [i.field for i in validate_rule_data(PACK, {**RULE_DATA, "license_line": "maybe"})] == ["license_line"]


def test_with_the_line_off_the_license_data_is_no_longer_required_but_is_still_checked_when_given():
    assert validate_rule_data(PACK, OFF) == []
    assert validate_rule_data(PACK, {**RULE_DATA, **OFF}) == []
    assert [i.field for i in validate_rule_data(PACK, {"license_line": "off", "license_number": "12x"})] == [
        "license_number"
    ]
    assert {i.field for i in validate_rule_data(PACK, {})} == {"license_number", "license_state"}  # default on


def test_the_hard_rule_text_mentions_the_license_only_while_it_is_required():
    on = " ".join(pack_hard_rules(PACK, RULE_DATA)).lower()
    off = " ".join(pack_hard_rules(PACK, OFF)).lower()
    assert "license" in on and "real projects" in on
    assert "licen" not in off and "cslb" not in off and "real projects" in off
    # A pack that does not declare the capability returns its hard rules, unchanged.
    assert pack_hard_rules(PS_PACK, {}) == tuple(PS_PACK.hard_rules)


def _render(**overrides) -> str:
    context = dict(
        business_name="Test Contractor", description="Fictional.", audience=["Homeowners"],
        voice_samples=["A fictional voice sample."], owner_edits=[], rejected_ideas=[],
        idea_title="A fictional idea", idea_summary="Fictional summary.",
        captures=[{"id": "c1", "content": "Fictional note.", "source_url": "", "source_title": "",
                   "origin_app": "", "verified": True, "kind": "research",
                   "media_type": "", "owner_note": "", "photo_description": ""}],
        today="Saturday, November 14, 2026", network_name="Instagram", max_length=2200,
        hard_rules=list(pack_hard_rules(PACK, RULE_DATA)), languages=["en", "es"],
        required_lines=["CSLB Lic. #0000000"], owner_language="es", business_facts={},
    )
    context.update(overrides)
    return PACK.generation_prompt.render(**context)


def test_with_the_line_off_the_prompt_does_not_ask_for_it_or_mention_it():
    prompt = _render(required_lines=[], hard_rules=list(pack_hard_rules(PACK, OFF)))
    assert "licen" not in prompt.lower() and "cslb" not in prompt.lower()
    assert "the limit of 2200 characters applies to all the texts together. keep each text" in prompt.lower()


def test_with_the_line_on_the_prompt_asks_for_it_exactly():
    prompt = _render()
    assert "CSLB Lic. #0000000" in prompt and "license" in prompt.lower()


def test_the_prompt_gives_the_facts_exactly_as_stored_and_says_they_are_the_only_ones():
    facts = {"phone": PHONE, "website": SITE, "email": EMAIL}
    prompt = _render(business_facts=facts)
    for kind, value in facts.items():
        assert f"- {kind}: {value}\n" in prompt
    assert "only contact details you may use" in prompt
    assert "Do not write any phone number" not in prompt


def test_with_no_facts_the_prompt_forbids_contact_details():
    prompt = _render(business_facts={})
    assert "Do not write any phone number, website or email address" in prompt


@pytest.mark.parametrize(("languages", "expected"), [(["es"], "only in Spanish"), (["en"], "only in English"),
                                                      (["es", "en"], "Spanish and English, in that order")])
def test_the_prompt_names_the_languages_of_this_post_in_order(languages, expected):
    assert expected in _render(languages=languages)


# -- 2 + 3. through the generator, the way production calls it ---------------------------------------------


def _generator_inputs(**profile_overrides):
    bid = uuid4()
    cap = CaptureOut(id=uuid4(), business_id=bid, source_type="text", content="Fictional note.",
                     classification="business_relevant", created_at=NOW)
    idea = IdeaOut(id=uuid4(), business_id=bid, status="new", title="Fictional", captures=[cap],
                   created_at=NOW, updated_at=NOW)
    profile = BusinessProfileOut(
        id=uuid4(), business_id=bid, created_at=NOW, updated_at=NOW, name="Test Contractor",
        rule_data=dict(RULE_DATA), owner_language="es", **profile_overrides,
    )
    return bid, idea, [cap], profile


@pytest.fixture
def nebius_settings() -> Settings:
    return Settings(_env_file=None, DATABASE_URL="postgresql+asyncpg://u:p@h/db", NEBIUS_API_KEY="k",
                    NEBIUS_TEXT_MODEL="acme/text-test")


async def _generate(nebius_settings, *, languages=None, **profile_overrides):
    bid, idea, caps, profile = _generator_inputs(**profile_overrides)
    fake = FakeNebiusClient([{"texts": {"en": "a", "es": "b"}, "post_text": "a", "claims": []}])
    gen = NebiusGenerator(fake, nebius_settings, business_id=bid)
    await gen.generate(idea, caps, profile, GenerationMemory(), NETWORK, PACK, languages=languages)
    (call,) = fake.calls
    return call


async def test_the_generator_prompt_carries_the_facts_and_the_post_languages(nebius_settings):
    call = await _generate(
        nebius_settings, languages=["es"],
        business_facts=BusinessFacts(phone=PHONE, website=SITE),
    )
    prompt = call.messages[0]["content"]
    assert f"- phone: {PHONE}\n" in prompt and f"- website: {SITE}\n" in prompt and "email:" not in prompt
    assert "only in Spanish" in prompt
    assert call.response_schema == multi_language_schema(("es",))  # one language: one required text


async def test_the_generator_uses_the_business_default_and_then_the_pack(nebius_settings):
    prompt = (await _generate(nebius_settings, default_languages=["es", "en"])).messages[0]["content"]
    assert "Spanish and English, in that order" in prompt
    call = await _generate(nebius_settings)
    assert "English and Spanish, in that order" in call.messages[0]["content"]
    assert isinstance(call.response_schema, dict)  # several languages: one text per language


async def test_a_request_beats_the_default(nebius_settings):
    prompt = (await _generate(nebius_settings, languages=["en"], default_languages=["es"])).messages[0]["content"]
    assert "only in English" in prompt


async def test_with_the_line_off_the_generator_prompt_never_mentions_the_license(nebius_settings):
    bid, idea, caps, profile = _generator_inputs()
    profile = profile.model_copy(update={"rule_data": dict(OFF)})
    fake = FakeNebiusClient([{"post_text": "a", "claims": []}])
    await NebiusGenerator(fake, nebius_settings, business_id=bid).generate(
        idea, caps, profile, GenerationMemory(), NETWORK, PACK, languages=["en"]
    )
    prompt = fake.calls[0].messages[0]["content"].lower()
    assert "licen" not in prompt and "cslb" not in prompt


# -- 3. post languages -----------------------------------------------------------------------------------


def test_languages_resolve_request_then_default_then_the_pack():
    assert resolve_post_languages(PACK, ["es"], ["en"]) == ("es",)
    assert resolve_post_languages(PACK, ["es", "en"], []) == ("es", "en")
    assert resolve_post_languages(PACK, None, ["es", "en"]) == ("es", "en")
    assert resolve_post_languages(PACK, None, []) == ("en", "es")
    assert resolve_post_languages(PS_PACK, None, []) == ("en",)


def test_a_stored_default_the_pack_no_longer_supports_is_filtered_not_raised():
    assert resolve_post_languages(PACK, None, ["fr", "es"]) == ("es",)
    assert resolve_post_languages(PACK, None, ["fr"]) == ("en", "es")


@pytest.mark.parametrize("bad", [[], ["fr"], ["en", "en"], ["en", "fr"]])
def test_an_invalid_request_is_refused(bad):
    with pytest.raises(InvalidLanguagesError):
        resolve_post_languages(PACK, bad, [])


def test_professional_services_writes_english_unless_asked_and_also_supports_spanish():
    assert resolve_post_languages(PS_PACK, None, []) == ("en",)
    assert resolve_post_languages(PS_PACK, ["en"], []) == ("en",)
    assert resolve_post_languages(PS_PACK, ["es"], []) == ("es",)
    assert resolve_post_languages(PS_PACK, ["en", "es"], []) == ("en", "es")
    assert resolve_post_languages(PS_PACK, None, ["es", "en"]) == ("es", "en")
    with pytest.raises(InvalidLanguagesError):
        resolve_post_languages(PS_PACK, ["fr"], [])


def test_default_languages_are_validated_against_the_pack():
    assert validate_default_languages(PACK, []) == []
    assert validate_default_languages(PACK, ["es", "en"]) == []
    assert [i.field for i in validate_default_languages(PACK, ["es", "es"])] == ["default_languages"]
    assert validate_default_languages(PS_PACK, ["es"]) == []
    assert [i.field for i in validate_default_languages(PS_PACK, ["fr"])] == ["default_languages"]


@settings(max_examples=200)
@given(
    languages=st.lists(st.sampled_from(["en", "es"]), min_size=1, max_size=2, unique=True),
    bodies=st.fixed_dictionaries({lang: st.text("abc .", max_size=30).filter(lambda t: t.strip()) for lang in ("en", "es")}),
    has_line=st.booleans(),
    setting=st.sampled_from([None, "on", "off"]),
)
def test_property_a_post_is_checked_in_the_languages_it_was_generated_with(languages, bodies, has_line, setting):
    """Whatever the pack lists, only the post's own languages are required to carry the line."""
    rule_data = {**RULE_DATA, **({"license_line": setting} if setting else {})}
    line = "CSLB Lic. #0000000"
    required = setting != "off"
    # With the line off nothing is written: its digits would be ordinary, unclaimed numbers.
    written = has_line and required
    texts = {lang: f"{bodies[lang]}\n{line}" if written else bodies[lang] for lang in languages}
    report = run_post_checks(PACK, rule_data, texts, [], NETWORK)
    assert report.compliant == (written or not required)
    if not report.compliant:
        failure = next(f for f in report.failures if f.check_slug == "required_lines")
        assert {m["language"] for m in failure.data["missing"]} == set(languages)  # never a language it lacks by design


# -- the seed: facts and languages ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def seed_apps(tmp_path_factory):
    root = tmp_path_factory.mktemp("decisions-apps")
    shutil.copytree(REPO_APPS / "construction" / "style", root / "construction" / "style",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (root / "construction" / "businesses" / "test-contractor").mkdir(parents=True)
    return root


def _seed(apps, **profile):
    base = {"name": "Test Contractor", "rule_data": dict(RULE_DATA)}
    base.update(profile)
    path = apps / "construction" / "businesses" / "test-contractor" / "profile.json"
    path.write_text(json.dumps({"style_pack": "construction", "profile": base}), encoding="utf-8")
    return read_seed_file("construction", "test-contractor", apps)


def test_the_seed_accepts_facts_default_languages_and_the_line_off(seed_apps):
    seed = _seed(seed_apps, business_facts={"phone": PHONE}, default_languages=["es", "en"],
                 rule_data=dict(OFF))
    assert seed.profile.business_facts.as_dict() == {"phone": PHONE}
    assert seed.profile.default_languages == ["es", "en"]
    assert seed.profile.rule_data == OFF


def test_the_seed_refuses_a_todo_marker_in_a_fact_by_path_only(seed_apps):
    with pytest.raises(SeedError) as info:
        _seed(seed_apps, business_facts={"phone": "TODO(owner): your phone"})
    assert "profile.business_facts.phone" in str(info.value) and "your phone" not in str(info.value)


def test_the_seed_refuses_an_address_a_bad_language_and_a_bad_setting(seed_apps):
    with pytest.raises(SeedError, match="business_facts"):
        _seed(seed_apps, business_facts={"address": "1 Fictional Street"})
    with pytest.raises(SeedError, match="default_languages"):
        _seed(seed_apps, default_languages=["fr"])
    with pytest.raises(SeedError, match=r"profile\.rule_data\.license_line"):
        _seed(seed_apps, rule_data={**RULE_DATA, "license_line": "sometimes"})


def test_the_shipped_files_still_hold_the_same_promises():
    # ContaBu is untouched and valid without any of the new fields.
    seed = read_seed_file("professional-services", "contabu", REPO_APPS)
    assert seed.profile.business_facts.as_dict() == {} and seed.profile.default_languages == []
    # The shipped construction profile mentions no license rule of its own: the pack supplies it, or drops it.
    raw = json.loads((REPO_APPS / "construction/businesses/master-of-the-fixes/profile.json").read_text("utf-8"))
    assert not any("licen" in rule.lower() for rule in raw["profile"]["hard_rules"])
