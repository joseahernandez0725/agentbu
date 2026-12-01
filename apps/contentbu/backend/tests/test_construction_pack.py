"""The construction app (pack, rule data, TODO markers, prompts) and the generic capabilities it uses.

Pure tests: no database, no network. Business data is always fictional (``Test Contractor``, license
``0000000``) and built at run time in a temporary apps directory; the shipped ``profile.json`` is only
read to prove that it is refused while it holds TODO markers.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from repo_paths import INDUSTRIES
from agentbu.profile_rules import find_todo_markers, validate_rule_data
from agentbu.seed import SeedError, read_seed_file
from contentbu.pack import load_style_pack
from agentbu.style.capabilities import (
    pack_capture_inputs,
    pack_languages,
    pack_required_lines,
    pack_rule_data_fields,
    pack_trade_terms,
)
from agentbu.style.types import RuleDataError
from contentbu.pack import StylePack

VALID_RULE_DATA = {"license_number": "0000000", "license_state": "CA"}


def fictional_profile(**overrides) -> dict:
    profile = {
        "name": "Test Contractor",
        "description": "A fictional contractor used only by tests.",
        "audience": ["Fictional homeowners"],
        "topics": ["fictional topic"],
        "trusted_sources": ["example.com"],
        "voice_samples": ["A fictional voice sample."],
        "hard_rules": ["A fictional rule."],
        "owner_language": "es",
        "rule_data": dict(VALID_RULE_DATA),
    }
    profile.update(overrides)
    return {"style_pack": "construction", "profile": profile}


@pytest.fixture(scope="module")
def apps_dir(tmp_path_factory) -> Path:
    """A temporary apps directory holding the real construction pack and no real business."""
    root = tmp_path_factory.mktemp("apps")
    shutil.copytree(
        INDUSTRIES / "construction",
        root / "construction",
        ignore=shutil.ignore_patterns("__pycache__", "businesses"),
    )
    (root / "construction" / "businesses" / "test-contractor").mkdir(parents=True)
    return root


def write_profile(apps_dir: Path, data: dict) -> None:
    path = apps_dir / "construction" / "businesses" / "test-contractor" / "profile.json"
    path.write_text(json.dumps(data), encoding="utf-8")


# -- capabilities: a pack that declares none gets the defaults ----------------------------------


def test_professional_services_gets_every_default():
    pack = load_style_pack("professional-services")
    assert pack_languages(pack) == ("en", "es")  # supported since the professional-services languages work
    assert pack_capture_inputs(pack) == ("text",)
    assert pack_rule_data_fields(pack) == ()
    assert pack_required_lines(pack, {}) == ()
    assert pack_trade_terms(pack) == frozenset()
    assert isinstance(pack, StylePack)


def test_professional_services_declares_no_construction_capability():
    pack = load_style_pack("professional-services")
    for name in ("capture_inputs", "rule_data_fields", "required_lines", "trade_terms"):
        assert not hasattr(pack, name)


# -- the construction pack ---------------------------------------------------------------------


def test_construction_pack_loads_by_path_with_its_declarations():
    pack = load_style_pack("construction")
    assert isinstance(pack, StylePack)
    assert pack.slug == "construction"
    assert {n.slug: n.max_length for n in pack.networks().values()} == {"instagram": 2200, "facebook": 63206}
    assert pack_languages(pack) == ("en", "es")
    assert pack_capture_inputs(pack) == ("photo", "text")
    assert [c.slug for c in pack.deterministic_checks] == [
        "length_limit", "number_coverage", "required_lines", "own_voice", "never_a_price", "no_offer",
    ]
    assert [r.slug for r in pack.advisory_rules] == [
        "real_projects_only",
        "no_unsourced_claims_about_work_or_prices",
        "research_not_presented_as_own_work",
    ]
    assert {"HVAC", "GFCI", "ADU"} <= pack_trade_terms(pack)


def test_license_line_is_built_from_rule_data():
    pack = load_style_pack("construction")
    assert pack_required_lines(pack, VALID_RULE_DATA) == ("CSLB Lic. #0000000",)


@pytest.mark.parametrize(
    ("rule_data", "field"),
    [
        ({}, "license_number"),
        ({"license_number": "12ab", "license_state": "CA"}, "license_number"),
        ({"license_number": "123456789", "license_state": "CA"}, "license_number"),
        ({"license_number": "0000000", "license_state": "NY"}, "license_state"),
        ({"license_number": "0000000"}, "license_state"),
    ],
)
def test_invalid_rule_data_raises_with_the_field_name_only(rule_data, field):
    pack = load_style_pack("construction")
    with pytest.raises(RuleDataError) as info:
        pack_required_lines(pack, rule_data)
    assert info.value.field == field
    assert "0000000" not in str(info.value)


# -- TODO markers and rule data validation ------------------------------------------------------


def test_find_todo_markers_reports_paths_not_values():
    doc = {"a": "fine", "b": ["ok", "TODO(owner): secret-ish"], "c": {"d": "TODO(owner)"}}
    assert find_todo_markers(doc) == ["b[1]", "c.d"]
    assert "secret-ish" not in " ".join(find_todo_markers(doc))


def test_validate_rule_data_reports_missing_invalid_and_unknown_keys():
    pack = load_style_pack("construction")
    assert validate_rule_data(pack, VALID_RULE_DATA) == []
    issues = {i.field: i.message for i in validate_rule_data(pack, {"license_number": "x", "licence_state": "CA"})}
    assert set(issues) == {"license_number", "license_state", "licence_state"}  # typo reported, not ignored


def test_professional_services_has_no_rule_data_so_unknown_keys_fail():
    pack = load_style_pack("professional-services")
    assert validate_rule_data(pack, {}) == []
    assert [i.field for i in validate_rule_data(pack, {"license_number": "1"})] == ["license_number"]


def test_shipped_profile_is_refused_and_lists_the_todo_paths():
    with pytest.raises(SeedError) as info:
        read_seed_file("construction", "master-of-the-fixes", INDUSTRIES)
    message = str(info.value)
    for path in (
        "profile.topics[0]",
        "profile.trusted_sources[0]",
        "profile.voice_samples[0]",
        "profile.rule_data.license_number",
        "profile.rule_data.license_state",
    ):
        assert path in message
    assert "your contractor license number" not in message  # paths only, never the placeholder text


def test_shipped_profile_holds_only_brief_facts_and_todo_markers():
    raw = json.loads((INDUSTRIES / "construction/businesses/master-of-the-fixes/profile.json").read_text("utf-8"))
    profile = raw["profile"]
    assert profile["name"] == "Master of the Fixes"
    assert profile["owner_language"] == "es"
    for key in ("topics", "trusted_sources", "voice_samples"):
        assert all(item.startswith("TODO(owner)") for item in profile[key])
    assert all(v.startswith("TODO(owner)") for v in profile["rule_data"].values())


def test_fictional_fixture_loads_and_passes_rule_data_validation(apps_dir):
    write_profile(apps_dir, fictional_profile())
    seed = read_seed_file("construction", "test-contractor", apps_dir)
    assert seed.profile.rule_data == VALID_RULE_DATA
    assert seed.profile.owner_language == "es"
    assert validate_rule_data(load_style_pack("construction"), seed.profile.rule_data) == []


def test_seed_refuses_invalid_rule_data_naming_the_field(apps_dir):
    write_profile(apps_dir, fictional_profile(rule_data={"license_number": "0000000", "license_state": "calif"}))
    with pytest.raises(SeedError, match=r"profile\.rule_data\.license_state"):
        read_seed_file("construction", "test-contractor", apps_dir)


def test_seed_accepts_another_state_code_but_it_has_no_license_line(apps_dir):
    # A US state code is valid data; the required_lines check then fails at generation (no template for it).
    write_profile(apps_dir, fictional_profile(rule_data={"license_number": "0000000", "license_state": "NY"}))
    seed = read_seed_file("construction", "test-contractor", apps_dir)
    with pytest.raises(RuleDataError) as info:
        pack_required_lines(load_style_pack("construction"), seed.profile.rule_data)
    assert info.value.field == "license_state"


def test_contabu_still_validates_against_its_pack():
    seed = read_seed_file("professional-services", "contabu", INDUSTRIES)
    assert seed.profile.rule_data == {} and seed.profile.owner_language == "en"


# -- prompts -----------------------------------------------------------------------------------

_CAPTURE = {
    "id": "00000000-0000-0000-0000-000000000001",
    "content": "Fictional note.",
    "source_url": "",
    "source_title": "",
    "origin_app": "",
    "captured_at": "2026-11-13",
    "verified": True,
    "kind": "research",
    "media_type": "",
    "owner_note": "",
    "photo_description": "",
}


def _generation_kwargs(**overrides):
    kwargs = dict(
    business_name="Test Contractor",
    description="Fictional.",
    audience=["Homeowners"],
    voice_samples=["A fictional voice sample."],
    owner_edits=[
        {"original": "Hello.", "edited": "Hi.", "language": "en"},
        {"original": "Hola.", "edited": "Buenas.", "language": "es"},
    ],
    rejected_ideas=[],
    idea_title="A fictional idea",
    idea_summary="Fictional summary.",
    captures=[_CAPTURE],
    today="Friday, November 13, 2026",
    network_name="Instagram",
    max_length=2200,
    hard_rules=["A rule."],
    languages=["en", "es"],
    required_lines=["CSLB Lic. #0000000"],
    owner_language="es",
    business_facts={},
    )
    kwargs.update(overrides)
    return kwargs


def test_every_construction_prompt_renders_with_strict_undefined():
    pack = load_style_pack("construction")
    common = {"business_name": "Test Contractor", "audience": ["Homeowners"], "topics": ["Remodeling"]}
    assert "Fictional note." in pack.classification_prompt.render(content="Fictional note.", **{k: common[k] for k in ("topics", "audience")})
    idea = pack.idea_prompt.render(
        business_name="Test Contractor",
        topics=["Remodeling"],
        audience=["Homeowners"],
        captures=[_CAPTURE],
        rejected_ideas=[],
        today="Friday, November 13, 2026",
        kind="photo",
        avoid_numbers=[],
    )
    assert "photo of a real job" in idea
    generation = pack.generation_prompt.render(**_generation_kwargs())
    assert "CSLB Lic. #0000000" in generation and "[es]" in generation and "Buenas." in generation
    review = pack.review_prompt.render(post_text="Hi.", advisory_rules=pack.advisory_rules, owner_language="es")
    assert "real_projects_only" in review and "Spanish" in review


def test_idea_prompt_asks_for_spanish_only_when_the_owner_reads_spanish():
    pack = load_style_pack("construction")
    args = dict(
        business_name="Test Contractor", topics=[], audience=[], captures=[_CAPTURE], rejected_ideas=[],
        today="Friday", kind="research", avoid_numbers=[],
    )
    assert "in Spanish" in pack.idea_prompt.render(owner_language="es", **args)
    assert "in Spanish" not in pack.idea_prompt.render(owner_language="en", **args)
    assert "in Spanish" not in pack.idea_prompt.render(**args)  # optional variable


def test_generation_prompt_forbids_citations_in_texts_and_ends_with_the_output_shape():
    """Review fix after real calls: the model wrote "(source: <id>)" inside texts and left claims empty."""
    pack = load_style_pack("construction")
    for languages in (["en"], ["en", "es"]):
        prompt = pack.generation_prompt.render(**_generation_kwargs(languages=languages)).rstrip()
        assert "Never write a capture id, a citation" in prompt
        assert "inside a text" in prompt and "Sources go only in the" in prompt
        assert "Contact details go only in the closing invitation" in prompt
        last_line = prompt.splitlines()[-1]
        shape = '{"claims": [{"text": "...", "source_capture_id": "<capture id>"}], "texts": {'
        assert last_line.startswith("Respond only with JSON, claims first: " + shape)
        assert last_line.endswith("}}")
        for language in languages:
            assert f'"{language}": "..."' in last_line
        # The output shape is the last thing in the prompt: no rule follows it.
        assert prompt.count("Respond only with JSON") == 1


def test_generation_prompt_asks_for_real_line_breaks_and_latin_american_spanish_in_every_language_branch():
    pack = load_style_pack("construction")
    for languages in (["en"], ["es"], ["en", "es"]):
        prompt = pack.generation_prompt.render(**_generation_kwargs(languages=languages))
        assert "real line breaks: a blank line between paragraphs and a new line before each bullet" in prompt
        assert "Never put bullets on one line separated by spaces" in prompt
    assert "Latin American Spanish" in pack.generation_prompt.render(**_generation_kwargs(languages=["es"]))
    assert "Latin American" not in pack.generation_prompt.render(**_generation_kwargs(languages=["en"]))
