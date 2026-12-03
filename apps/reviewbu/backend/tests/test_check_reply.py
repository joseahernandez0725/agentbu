"""``check_reply`` step by step (Requirements 6 and 7), with no model and no database."""
from __future__ import annotations

import pytest

from agentbu.components.fakes import FakePriceReviewer
from app_support import BUSINESS_ID, PRIVATE_TEXTS, PUBLIC_PHONE, SAFE_REPLY, profile_object
from reviewbu.checks import (
    check_reply,
    digit_runs,
    find_offer_rules,
    find_promises,
    has_uncovered_number,
    uses_full_name,
    without_public_contact,
)
from agentbu.tools.facts import public_facts

PROFILE = profile_object()
FACTS = public_facts(PROFILE)


async def check(text, *, rating=None, name=None, reviewer=None, language="en"):
    return await check_reply(
        text, language=language, profile=PROFILE, rating=rating, reviewer_name=name,
        reviewer=reviewer or FakePriceReviewer(), business_id=BUSINESS_ID,
    )


async def test_a_plain_reply_with_the_public_phone_is_accepted_and_asks_the_model_review_once():
    reviewer = FakePriceReviewer()
    verdict = await check(SAFE_REPLY, reviewer=reviewer)
    assert verdict.accepted and verdict.rules == ()
    assert len(reviewer.calls) == 1


@pytest.mark.parametrize("text,rule", [
    ("", "empty"),
    ("   ", "empty"),
    ("x" * 901, "too_long"),
    ("Thanks, see [removed] ok", "reviewer_detail:marker"),
    ("It costs $90 for that.", "price:"),
    ("We will give a 10% off discount.", "offer:discount"),
    ("Pídelo gratis, sin costo.", "offer:gratis"),
    ("We guarantee it will be fixed.", "promise:guarantee"),
    ("Call 408 555 0142 now.", "reviewer_detail:contact"),
    ("Write to ana@example.com please.", "reviewer_detail:contact"),
    ("We were at 4412 Oak Street.", "number:uncovered"),
    ("Thanks for the review, we have 20 years of work.", "number:uncovered"),
])
async def test_each_step_names_its_rule(text, rule):
    verdict = await check(text)
    assert not verdict.accepted
    assert any(r == rule or r.startswith(rule) for r in verdict.rules), verdict.rules


async def test_a_private_value_of_the_business_is_refused_with_its_field_name():
    for private in PRIVATE_TEXTS:
        verdict = await check(f"Thanks. {private}.")
        assert not verdict.accepted
        assert any(r.startswith("private:") for r in verdict.rules), (private, verdict.rules)


async def test_every_code_step_is_reported_together_and_the_model_review_is_not_asked():
    reviewer = FakePriceReviewer()
    verdict = await check("We guarantee a free estimate, call 408 555 0142.", reviewer=reviewer)
    assert {"offer:free_service", "promise:guarantee", "reviewer_detail:contact"} <= set(verdict.rules)
    assert reviewer.calls == []


async def test_the_guards_fixed_sentence_is_never_the_text_and_a_review_that_says_price_refuses():
    verdict = await check(SAFE_REPLY, reviewer=FakePriceReviewer(default=True))
    assert verdict.rules == ("price:review",)


async def test_a_review_that_fails_or_a_missing_reviewer_fails_closed():
    assert (await check(SAFE_REPLY, reviewer=FakePriceReviewer([RuntimeError("down")]))).rules == ("review_failed",)
    verdict = await check_reply(SAFE_REPLY, language="en", profile=PROFILE, rating=None, reviewer_name=None,
                                reviewer=None, business_id=BUSINESS_ID)
    assert verdict.rules == ("review_unavailable",)


async def test_the_rating_may_be_repeated_and_other_numbers_may_not():
    assert (await check("Thanks for the 5 stars!", rating=5)).accepted
    assert not (await check("Thanks for the 4 stars!", rating=5)).accepted
    assert (await check("We are open Monday to Friday, 8 am to 5 pm.")).accepted


async def test_the_first_name_is_allowed_and_the_full_name_or_a_later_word_is_not():
    assert (await check("Thank you, Maria, for the review.", name="Maria Lopez Duarte")).accepted
    for text in ("Thank you, Maria Lopez Duarte.", "Thank you, Ms Lopez.", "Gracias, señora DUARTE."):
        verdict = await check(text, name="Maria Lopez Duarte")
        assert "name:full" in verdict.rules, text


async def test_the_other_languages_phrases_are_found():
    assert "gratis" in [r for r in find_offer_rules("¡Sale gratis!")]
    assert find_promises("Te lo garantizo, lo arreglamos mañana") == ["garantizamos", "lo_arreglamos"]
    assert find_promises("Haremos el reembolso") == ["reembolso"]


@pytest.mark.parametrize("text", [
    "We are glad to help. Feel free to call.",
    "We repair gutters and clean sinks.",
    "Sorry about the wait. We'll be happy to talk it over.",
    "Sin goteo y sin prisa. Estamos para ayudarte.",
    "Gracias por tu reseña, te esperamos.",
    "We make every effort to do it right the first time.",
])
def test_ordinary_phrases_are_not_promises(text):
    assert find_promises(text) == []


@pytest.mark.parametrize("text", ["We guarantee it", "100% satisfaction", "money back", "We'll fix it", "We will repair it", "We\u2019ll replace it"])
def test_the_listed_english_promises_fire(text):
    assert find_promises(text)


def test_the_public_phone_is_taken_out_before_the_private_scan_and_other_formats_are_not():
    assert PUBLIC_PHONE not in without_public_contact(f"Call {PUBLIC_PHONE} today", FACTS)
    assert "555" in without_public_contact("Call 555-555-0101 today", FACTS)


def test_digit_runs_read_any_scripts_digits_and_coverage_is_by_run():
    assert digit_runs("a 12 b \u0663\u0664 c 7") == {"12", "34", "7"}
    assert not has_uncovered_number("Open 8 to 5", FACTS, None)
    assert has_uncovered_number("Open 8 to 6", FACTS, None)


def test_a_single_word_name_forbids_nothing():
    assert not uses_full_name("Maria Maria", "Maria", FACTS)
    assert not uses_full_name("Santa Clara", "Ana Clara", FACTS)  # a later word that is also a public word
