"""Property: no price-shaped text ever reaches the customer (code layer, review stubbed to "no price")."""
from __future__ import annotations

import asyncio
import unicodedata
from uuid import uuid4

from hypothesis import given, settings
from hypothesis import strategies as st

from agentbu.components.fakes import FakePriceReviewer
from agentbu.tools.guard import guard_answer
from agentbu.tools.prices import FIXED_SENTENCES, find_prices

# Words that cannot form a price, a time marker or a number. Nothing here may match by itself.
SAFE_WORDS = ["please", "gracias", "today", "hoy", "maybe", "soon", "pronto", "friend", "amigo", "we", "can", "come", "visit", "roof"]
safe_text = st.lists(st.sampled_from(SAFE_WORDS), min_size=0, max_size=6).map(" ".join)

amount = st.integers(min_value=1, max_value=99_999)


def _thousands(n: int) -> str:
    return f"{n:,}"


def _thousands_es(n: int) -> str:
    return f"{n:,}".replace(",", ".")


# "between X and Y" is read as money for any two amounts; "X to Y" with two years is a span of years (see tools/prices.py).
any_pair = st.tuples(st.integers(25, 5000), st.integers(25, 5000))
pairs = st.tuples(st.integers(25, 5000), st.integers(25, 5000)).filter(
    lambda t: not (1900 <= t[0] <= 2100 and 1900 <= t[1] <= 2100)
)

price_templates = st.one_of(
    amount.map(lambda n: f"${n}"),
    amount.map(lambda n: f"US$ {_thousands(n)}"),
    amount.map(lambda n: f"{n} USD"),
    amount.map(lambda n: f"{_thousands(n)} dollars"),
    amount.map(lambda n: f"{_thousands_es(n)} d\u00f3lares"),
    amount.map(lambda n: f"{n} pesos"),
    amount.map(lambda n: f"\u20ac{n}"),
    amount.map(lambda n: f"{n} bucks"),
    amount.map(lambda n: f"from ${n}"),
    amount.map(lambda n: f"desde {n} d\u00f3lares"),
    amount.map(lambda n: f"{n} per hour"),
    amount.map(lambda n: f"{n} por hora"),
    amount.map(lambda n: f"${n}/hr"),
    amount.map(lambda n: f"the price is {n}"),
    amount.map(lambda n: f"cuesta {n}"),
    amount.map(lambda n: f"starting at {n}"),
    amount.map(lambda n: f"a partir de {n}"),
    any_pair.map(lambda t: f"between {t[0]} and {t[1]}"),
    any_pair.map(lambda t: f"entre {t[0]} y {t[1]}"),
    pairs.map(lambda t: f"{t[0]} to {t[1]}"),
    st.sampled_from(["dollars", "d\u00f3lares", "bucks", "hourly", "by the hour"]),
)

variants = st.sampled_from(["same", "upper", "title", "no_accents"])


def _vary(text: str, how: str) -> str:
    if how == "upper":
        return text.upper()
    if how == "title":
        return text.title()
    if how == "no_accents":
        return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return text


@given(before=safe_text, price=price_templates, after=safe_text, how=variants, language=st.sampled_from(["en", "es"]))
@settings(max_examples=300, deadline=None)
def test_no_price_shaped_text_survives_the_guard(before, price, after, how, language):
    text = _vary(f"{before} {price} {after}".strip(), how)
    result = asyncio.run(
        guard_answer(text, language=language, reviewer=FakePriceReviewer(default=False), mode="live", business_id=uuid4())
    )
    assert result.refused, f"a price got through: {text!r}"
    assert result.text == FIXED_SENTENCES[language]
    assert not find_prices(result.text)


@given(text=safe_text.filter(bool))
@settings(max_examples=100, deadline=None)
def test_text_with_no_amount_and_no_price_word_passes_the_code_layer_unchanged(text):
    assert find_prices(text) == []
    result = asyncio.run(guard_answer(text, mode="demo"))
    assert (result.refused, result.text) == (False, text)
