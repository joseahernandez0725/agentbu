"""Layer 1 of "never a price": code that finds text stating or implying a price, in English and Spanish.

``find_prices`` is pure (no I/O). It is conservative: when unsure it matches, because the cost of a false positive is a
fixed sentence and the cost of a miss is a price a customer may hold the owner to. The words live in the tables below, so a
word is added in one place.

Policy for numbers that are not prices (the owner accepted it, Question 10): a bare number after "from"/"desde" is a time or
a quantity ("from 9 to 5", "desde las 9"); it is a price only when a currency sign, a currency word or a price unit is
near, and those rules match on their own. "Starting at 50" and "a partir de 50" are prices unless a time marker follows.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from agentbu.tools.normalize import normalize

# One amount: "50", "1,200", "1.200", "1 200", "12.50", "12,50".
_NUM = r"(?:\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"

_CURRENCY_SIGN = re.compile("[$\u20ac\u00a3\u00a5]")
_CURRENCY_WORD = re.compile(
    r"\b(?:dollars?|dolares|dolar|bucks?|usd|pesos?|euros?|eur|gbp|cents?|centavos?|dlls?|dls)\b"
)
_PRICE_UNIT = re.compile(
    r"\bper\s+(?:hour|hr|day|week|month|year|sq\.?\s?f\w*|square\s+(?:foot|feet|meter|metre)|foot|feet|ft|room|window|door"
    r"|job|visit|project|session|unit|item|linear\s+foot)\b"
    r"|\bpor\s+(?:hora|dia|semana|mes|ano|metro|metros|pie|pies|cuarto|habitacion|ventana|puerta|trabajo|visita|proyecto"
    r"|sesion|unidad|m2)\b"
    r"|\bby\s+the\s+(?:hour|day|week|month|job|project|visit|square\s+foot)\b"
    r"|\b(?:hourly|per-hour|por-hora)\b"
    r"|/\s?(?:hr|h|hora|hour|day|dia|sqft|sq\s?ft|ft|m2|mo|month)\b"
)
# A price noun or verb followed, on the same sentence, by an amount: "the price is 50", "cuesta 80".
_PRICE_WORD_AMOUNT = re.compile(
    r"\b(?:costs?|costing|priced?|prices|pricing|charges?|charged|charging|rates?|fees?|cuesta|cuestan|costo|costos|precio"
    r"|precios|cobra|cobran|cobramos|cobro|tarifas?)\b[^.\n!?]{0,20}?\b" + _NUM
)
_STARTING_AT = re.compile(
    r"\b(?:starting\s+(?:at|from)|starts?\s+(?:at|from)|a\s+partir\s+de)\s+(?:about\s+|around\s+|approximately\s+|aprox\w*\s+)?"
    + _NUM
)
_BETWEEN = re.compile(r"\b(?:between|entre)\s+(" + _NUM + r")\s+(?:and|y)\s+(" + _NUM + r")")
_DASH_RANGE = re.compile(r"(?<![\d-])(" + _NUM + r")\s*(?:-|\u2013|\u2014|to|a)\s*(" + _NUM + r")(?![\d-])")
_TIME_AFTER = re.compile(r"^\s?(?:am\b|pm\b|a\.m|p\.m|h\b|hs\b|hrs?\b|horas?\b|:\d|o'?clock)")

_MIN_BARE_RANGE = 25  # smaller pairs read as hours, ages or counts ("9 to 5", "de 9 a 5", "3-4 bedrooms")


@dataclass(frozen=True, slots=True)
class PriceMatch:
    """A piece of text that states or implies a price. ``rule`` names why; ``start``/``end`` index the normalized text."""

    rule: str
    start: int
    end: int


def _to_int(number: str) -> int:
    digits = re.sub(r"[ .,]", "", number)
    return int(digits) if digits else 0


def _looks_like_year_pair(a: int, b: int) -> bool:
    return 1900 <= a <= 2100 and 1900 <= b <= 2100


def _bare_range_is_price(text: str, match: re.Match[str], *, years_exempt: bool = True) -> bool:
    """A range with no currency or unit. "between X and Y" is read as money even for years ("between 1,900 and 2,100"),
    because it is rarely a span of years; "2010-2015" and "from 2010 to 2015" are spans of years."""
    first, second = _to_int(match.group(1)), _to_int(match.group(2))
    if first < _MIN_BARE_RANGE or second < _MIN_BARE_RANGE:
        return False
    if years_exempt and _looks_like_year_pair(first, second):
        return False
    if _TIME_AFTER.match(text[match.end() :]):
        return False
    # "555-1234" is a phone number, not a range.
    if "-" in match.group(0) and len(match.group(1)) == 3 and len(match.group(2)) == 4:
        return False
    return True


def find_prices(text: str) -> list[PriceMatch]:
    """Every Price_Shaped_Text in ``text``, in order of position (an empty list when there is none)."""
    folded = normalize(text)
    found: list[PriceMatch] = []

    def add(rule: str, match: re.Match[str]) -> None:
        found.append(PriceMatch(rule, match.start(), match.end()))

    for m in _CURRENCY_SIGN.finditer(folded):
        add("currency_sign", m)
    for m in _CURRENCY_WORD.finditer(folded):
        add("currency_word", m)
    for m in _PRICE_UNIT.finditer(folded):
        add("price_unit", m)
    for m in _PRICE_WORD_AMOUNT.finditer(folded):
        add("price_word_amount", m)
    for m in _STARTING_AT.finditer(folded):
        if not _TIME_AFTER.match(folded[m.end() :]):
            add("starting_at", m)
    for m in _BETWEEN.finditer(folded):
        if _bare_range_is_price(folded, m, years_exempt=False):
            add("range", m)
    for m in _DASH_RANGE.finditer(folded):
        if _bare_range_is_price(folded, m):
            add("range", m)
    return sorted(found, key=lambda p: (p.start, p.end))


def contains_price(text: str) -> bool:
    return bool(find_prices(text))


# What is sent in place of an answer that may state a price (owner-facing text, both languages).
FIXED_SENTENCES: dict[str, str] = {
    "en": "The owner will send you the quote.",
    "es": "El due\u00f1o te enviar\u00e1 la cotizaci\u00f3n.",
}
DEFAULT_LANGUAGE = "en"


def fixed_sentence(language: str) -> str:
    """The Fixed_Sentence of ``language`` (English for a language that has none)."""
    return FIXED_SENTENCES.get(language, FIXED_SENTENCES[DEFAULT_LANGUAGE])


__all__ = ["FIXED_SENTENCES", "PriceMatch", "contains_price", "find_prices", "fixed_sentence"]
