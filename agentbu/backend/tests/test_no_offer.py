"""The generic "no_offer" check: offers and promotions in English and Spanish, and the words that must not trip it."""
from __future__ import annotations

import pytest

from agentbu.checks import get_check
from agentbu.checks.no_offer import find_offers

OFFERS = [
    # English
    "Call us for a FREE estimate.",
    "Get a free quote today.",
    "A free inspection of your roof.",
    "Free consultation for every client.",
    "Free visit, no strings.",
    "A free assessment of the damage.",
    "Free check of your pipes.",
    "Free-estimate weekends.",
    "Done free of charge.",
    "There is no charge for the first call.",
    "Delivered at no cost.",
    "No obligation to hire us.",
    "We give a discount to new clients.",
    "Discounts on every job.",
    "Take 20% off this month.",
    "Bring this coupon.",
    "Our spring promo is here.",
    "A promotion for neighbors.",
    "This special offer ends soon.",
    "For a limited time only.",
    # Spanish, with and without accents
    "Cotización GRATIS.",
    "Una revisión gratuita.",
    "Visita gratuita a su casa.",
    "Inspecciones gratuitas.",
    "Servicio sin costo.",
    "Llamada sin cargo.",
    "Presupuesto sin compromiso.",
    "Un descuento para usted.",
    "Descuentos en cada trabajo.",
    "Con 15% de descuento.",
    "Traiga este cupón.",
    "Traiga este cupon.",
    "Una promoción para vecinos.",
    "Una promocion para vecinos.",
    "Tenemos una oferta especial.",
    "Ofertas especiales de otoño.",
    "Si nota un goteo, llámenos para un presupuesto GRATIS.",
]

NOT_OFFERS = [
    "Feel free to call us.",
    "Don't spend your free time on a leak.",
    "A leak-free shower starts with the right seal.",
    "Pipes that are free of rust last longer.",
    "Sin goteo, la ducha dura más.",
    "Un presupuesto es una estimación de costos.",
    "We bring a tool-free kit.",
    "Call us if you see a drip.",
    "Llámenos si nota un goteo.",
    "A drip of 10 drips per minute wastes water.",
    "Promotional posts are not allowed here.",
    "Compromiso con la calidad.",
]


@pytest.mark.parametrize("text", OFFERS)
def test_every_listed_offer_phrase_matches(text):
    assert find_offers(text), text
    assert not get_check("no_offer").check(text, [], None).passed  # type: ignore[arg-type]


@pytest.mark.parametrize("text", NOT_OFFERS)
def test_ordinary_words_do_not_match(text):
    assert find_offers(text) == [], text
    assert get_check("no_offer").check(text, [], None).passed  # type: ignore[arg-type]


def test_it_fails_with_the_rules_and_never_with_the_text():
    text = "Call us for a FREE estimate, with a discount."
    result = get_check("no_offer").check(text, [], None)  # type: ignore[arg-type]
    assert not result.passed and result.check_slug == "no_offer"
    assert result.data["rules"] == ["discount", "free_service"]
    assert "estimate" not in repr(result) and "FREE" not in repr(result)


def test_accents_and_case_are_ignored():
    assert find_offers("PROMOCIÓN") == find_offers("promocion") == ["promocion"]
