"""Layer 1 of "never a price": examples in English and Spanish, and the list of things that are not prices."""
from __future__ import annotations

import pytest

from agentbu.checks import get_check
from agentbu.tools.prices import FIXED_SENTENCES, contains_price, find_prices, fixed_sentence

PRICES = [
    # currency signs and words
    "It costs $50.",
    "Around US$ 1,200 for the job.",
    "That is 50 USD.",
    "About fifty dollars.",
    "Son cincuenta d\u00f3lares.",
    "1.200 pesos m\u00e1s o menos.",
    "Twenty bucks, tops.",
    "Just \u20ac40.",
    "DOLARES",
    # "from" and "desde" with a currency or unit
    "From $50 and up.",
    "Desde 50 d\u00f3lares.",
    "Starting at 50.",
    "A partir de 80.",
    "Starts at 120 for the first room.",
    # units
    "We charge by the hour",
    "Es por hora.",
    "$45/hr",
    "Billed per square foot.",
    "Cobramos por metro.",
    "Our hourly rate is fair.",
    # a price word near an amount
    "The price is 50.",
    "Cuesta 80 cada uno.",
    "La tarifa es 60.",
    "The rate of 40 applies.",
    # ranges
    "Between 50 and 80.",
    "Entre 50 y 80.",
    "50 to 80 for most jobs.",
    "Cuesta de 100-200",
]

NOT_PRICES = [
    "Call us at 555-1234.",
    "Call (415) 555-0199 or 800-555-1234.",
    "Open from 9 to 5, Monday to Friday.",
    "Abierto de 9 a 5.",
    "Estamos desde las 9.",
    "Open from 9am to 5pm.",
    "We start at 9 am.",
    "Starting at 9 am every day.",
    "Starting at 9:30 sharp.",
    "Founded in 2015.",
    "From 2010-2015 we grew.",
    "We built 3 bedrooms and 2 baths.",
    "Visit us at 123 Main Street.",
    "Write to jose@example.com.",
    "We serve the Bay Area.",
    "El due\u00f1o te enviar\u00e1 la cotizaci\u00f3n.",
    "The owner will send you the quote.",
    "",
]


@pytest.mark.parametrize("text", PRICES)
def test_price_shaped_text_is_found(text):
    assert find_prices(text), f"not found: {text!r}"
    assert contains_price(text)


@pytest.mark.parametrize("text", NOT_PRICES)
def test_text_that_is_not_a_price_is_left_alone(text):
    assert find_prices(text) == [], f"false positive: {text!r} -> {find_prices(text)}"


def test_the_fixed_sentences_exist_in_both_languages_and_are_not_prices():
    assert set(FIXED_SENTENCES) == {"en", "es"}
    for sentence in FIXED_SENTENCES.values():
        assert not contains_price(sentence)
    assert fixed_sentence("es") == FIXED_SENTENCES["es"]
    assert fixed_sentence("fr") == FIXED_SENTENCES["en"]  # a language with no sentence gets English


def test_accents_case_and_full_width_digits_do_not_hide_a_price():
    assert contains_price("D\u00d3LARES")
    assert contains_price("dolares")
    assert contains_price("\uff04\uff15\uff10")  # full-width $50


def test_the_check_is_registered_and_fails_with_the_rules_not_the_text():
    check = get_check("never_a_price")
    ok = check.check("We will call you back.", [], None)  # type: ignore[arg-type]
    assert ok.passed
    bad = check.check("It is $50 per hour.", [], None)  # type: ignore[arg-type]
    assert not bad.passed
    assert "currency_sign" in bad.data["rules"]
    assert "50" not in str(bad.data) and "50" not in (bad.reason or "")
