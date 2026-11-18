"""``guard_answer``: the Fixed_Sentence replaces a refused answer, the review only adds refusals, and it fails closed."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from agentbu.components.fakes import FakePriceReviewer
from agentbu.components.nebius import NebiusDailyLimitError, NebiusParseError
from agentbu.tools.guard import NebiusPriceReviewer, PriceReviewer, guard_answer
from agentbu.tools.prices import FIXED_SENTENCES

BUSINESS = uuid4()
CLEAN = "We can come by on Tuesday to see the roof."

PROFILE = SimpleNamespace(
    name="Acme Roofing",
    business_facts={"phone": "415-555-0100"},
    public_info={"services": ["roof repair"], "hours": ["Mon-Fri 8-5"], "areas": ["Oakland"]},
    description="Secret founder story about Diego",
    audience=[],
    topics=[],
    trusted_sources=[],
    voice_samples=["We never tell anyone our supplier Zentrix"],
    hard_rules=[],
    rule_data={"license_number": "LIC-998877"},
)


def run(text, **kwargs):
    return asyncio.run(guard_answer(text, **kwargs))


def test_a_clean_answer_passes_after_one_review_in_live_mode():
    reviewer = FakePriceReviewer([False])
    result = run(CLEAN, language="en", reviewer=reviewer, mode="live", business_id=BUSINESS)
    assert (result.text, result.refused) == (CLEAN, False)
    assert reviewer.calls == [("en", BUSINESS)]


@pytest.mark.parametrize("language", ["en", "es"])
def test_a_code_layer_match_is_replaced_by_the_fixed_sentence_of_the_language(language):
    result = run("It will be $50 per hour.", language=language, reviewer=FakePriceReviewer(default=False), mode="live", business_id=BUSINESS)
    assert result.refused and result.text == FIXED_SENTENCES[language]
    assert any(r.startswith("price:") for r in result.reasons)


def test_the_review_cannot_clear_what_the_code_layer_refused_and_is_not_even_asked():
    reviewer = FakePriceReviewer(default=False)
    result = run("Son 50 d\u00f3lares.", language="es", reviewer=reviewer, mode="live", business_id=BUSINESS)
    assert result.refused
    assert reviewer.calls == []


def test_a_review_that_says_price_refuses_a_text_the_code_layer_missed():
    result = run("Ask for a number between a nickel and a king's ransom.", language="en", reviewer=FakePriceReviewer([True]), mode="live", business_id=BUSINESS)
    assert result.refused and result.text == FIXED_SENTENCES["en"] and result.reasons == ("price:review",)


@pytest.mark.parametrize("error", [NebiusDailyLimitError(), NebiusParseError(), RuntimeError("boom")])
def test_a_failing_review_fails_closed(error):
    result = run(CLEAN, language="en", reviewer=FakePriceReviewer([error]), mode="live", business_id=BUSINESS)
    assert result.refused and result.text == FIXED_SENTENCES["en"] and result.reasons == ("review_failed",)


def test_live_mode_with_no_reviewer_fails_closed():
    result = run(CLEAN, language="en", reviewer=None, mode="live", business_id=BUSINESS)
    assert result.refused and result.reasons == ("review_unavailable",)


def test_demo_mode_skips_the_review_but_not_the_code_layer():
    reviewer = FakePriceReviewer(default=True)  # would refuse everything if it were asked
    assert run(CLEAN, reviewer=reviewer, mode="demo").text == CLEAN
    assert reviewer.calls == []
    assert run("$10", reviewer=reviewer, mode="demo").refused


def test_an_empty_answer_is_replaced():
    assert run("   ", mode="demo").refused


def test_a_private_value_in_the_answer_is_refused_and_the_reason_names_the_field_not_the_value():
    result = run("Our founder story is the Secret founder story about Diego.", language="en", profile=PROFILE, mode="demo")
    assert result.refused and result.reasons == ("private:description",)
    assert "Diego" not in " ".join(result.reasons)


def test_a_public_fact_is_not_a_leak():
    result = run("Call us at 415-555-0100 for roof repair in Oakland.", language="en", profile=PROFILE, mode="demo")
    assert not result.refused


def test_the_nebius_reviewer_asks_for_a_price_verdict_with_a_public_purpose():
    from agentbu.components.fakes import FakeNebiusClient
    from agentbu.testing.nebius_support import make_settings
    from agentbu.tools.guard import PRICE_REVIEW_PURPOSE, PriceReviewOut

    client = FakeNebiusClient([{"states_price": True}])
    settings = make_settings()  # never used to call anything: the client is a fake
    reviewer = NebiusPriceReviewer(client, settings)
    assert isinstance(reviewer, PriceReviewer)
    assert asyncio.run(reviewer.review("some answer", language="en", business_id=BUSINESS)) is True
    call = client.calls[0]
    assert call.purpose == PRICE_REVIEW_PURPOSE and PRICE_REVIEW_PURPOSE.startswith("public_")
    assert call.response_schema is PriceReviewOut and call.business_id == BUSINESS
    assert "some answer" in call.messages[0]["content"]
