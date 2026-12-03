"""A small check of which language a text is in: ``en``, ``es`` or ``None`` when it is unclear.

It exists only to catch a draft written in the wrong language (the model's own ``language`` field was not enough). It counts a few
dozen common words of each language and the letters only Spanish uses; it is deliberately small and decides only when one language
clearly leads. It is the app's own: it is not a copy of any other app's code. It never logs.
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[^\W\d_]+")
_SPANISH_LETTERS = re.compile("[\u00bf\u00a1\u00f1\u00e1\u00e9\u00ed\u00f3\u00fa\u00fc]")

_EN = frozenset(
    "the and you your for with our we is are was were it this that to of in on at thank thanks glad please have has if can will be "
    "so very not my do how much what from us about would could should when where who all any more some there here just now again "
    "sorry happy hours call help work job".split()
)
_ES = frozenset(
    "el la los las de del que y en un una unos unas para con por es son fue fueron muy gracias tu tus su sus nos nosotros lo al se mi "
    "te si como pero tambien tambi\u00e9n est\u00e1 esta estamos est\u00e1n ha han hemos hay m\u00e1s mas cuanto cu\u00e1nto quiero puedes "
    "trabajo excelente hola lamentamos visita otra vez normalmente cobran lunes viernes s\u00e1bado sabado ayuda llamar escribirnos "
    "estaremos gusto experiencia".split()
)


def detect(text: str) -> str | None:
    """``en`` or ``es`` when one language clearly leads in ``text``, else ``None`` (too short, mixed or unclear)."""
    words = _WORD.findall(text.lower())
    english = sum(1 for w in words if w in _EN)
    spanish = sum(1 for w in words if w in _ES) + 2 * len(_SPANISH_LETTERS.findall(text.lower()))
    if spanish > english and spanish >= 2:
        return "es"
    if english > spanish and english >= 2:
        return "en"
    return None


__all__ = ["detect"]
