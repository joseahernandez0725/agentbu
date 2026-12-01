"""The invented "FREE estimate" post (Demo Home Repairs): the construction pack now blocks it, and the generator
prompt forbids it. Fakes only; the real model was not run."""
from __future__ import annotations

import pytest

from contentbu.components.generator import UNIVERSAL_HARD_RULES
from contentbu.components import FakeNebiusClient, NebiusGenerator
from agentbu.checks import RuleChecker
from agentbu.config import Settings
from contentbu.pack import load_style_pack
from agentbu.style.types import CheckContext
from test_nebius_generator import _inputs

LINE = "CSLB Lic. #0000000"
EN = f"Water that keeps dripping from the shower can rot the wall. If you see a drip, call us for a FREE estimate.\n{LINE}"
ES = f"Si nota un goteo, llámenos para un presupuesto GRATIS.\n{LINE}"
CLEAN_EN = f"Water that keeps dripping from the shower can rot the wall. If you see a drip, call us.\n{LINE}"
CLEAN_ES = f"Si nota un goteo, llámenos.\n{LINE}"
CAPTION = "[en]\n{en}\n\n[es]\n{es}"


def _report(pack, en, es):
    network = pack.network("facebook")
    ctx = CheckContext({"en": en, "es": es}, ("en", "es"), (LINE,))
    return RuleChecker(pack.deterministic_checks).check(f"{en}\n\n{es}", [], network, ctx)


@pytest.fixture(scope="module")
def construction():
    return load_style_pack("construction", use_cache=False)


def test_a_post_with_a_free_estimate_fails_the_construction_report(construction):
    report = _report(construction, EN, ES)
    assert not report.compliant
    assert "no_offer" in [f.check_slug for f in report.failures]


def test_the_same_post_without_the_offer_does_not_fail_no_offer(construction):
    report = _report(construction, CLEAN_EN, CLEAN_ES)
    assert "no_offer" not in [f.check_slug for f in report.failures]
    assert "never_a_price" not in [f.check_slug for f in report.failures]


def test_a_price_in_a_construction_post_now_fails_never_a_price(construction):
    report = _report(construction, CLEAN_EN + " It costs $50.", CLEAN_ES)
    assert "never_a_price" in [f.check_slug for f in report.failures]


def test_both_packs_run_never_a_price_and_no_offer():
    for industry in ("construction", "professional-services"):
        slugs = load_style_pack(industry, use_cache=False).check_slugs
        assert "never_a_price" in slugs and "no_offer" in slugs


async def test_the_generator_prompt_carries_the_new_rules(construction):
    bid, idea, caps, profile, memory = _inputs()
    profile = profile.model_copy(update={"rule_data": {"license_number": "0000000", "license_state": "CA"}})
    fake = FakeNebiusClient([{"texts": {"en": "a", "es": "b"}, "claims": []}])
    settings = Settings(_env_file=None, DATABASE_URL="postgresql+asyncpg://u:p@h/db", NEBIUS_API_KEY="k")
    await NebiusGenerator(fake, settings, business_id=bid).generate(
        idea, caps, profile, memory, construction.network("facebook"), construction
    )
    prompt = fake.calls[0].messages[0]["content"]
    for rule in UNIVERSAL_HARD_RULES:
        assert rule in prompt
    assert "Never add an offer, a promotion, a discount, anything \"free\"" in prompt
    assert "only invite the reader to contact the business" in prompt
    assert "keep each claim's numbers and units exactly" in prompt
    assert "10 drips per minute" in prompt
