"""Small, safe repairs of a model draft before it is checked, and the checks for what cannot be repaired.

A draft is repaired only for artifacts that carry no meaning: a blank left where a name would go (", !", " ,"), a greeting with nothing after
it ("Hi - ..."), and "our public line" with no number. What cannot be repaired (a placeholder such as ``{name}``, an empty pair of brackets)
is found by ``find_slots`` and refused by ``check_reply``. Claims about a website or an email the business has not made public are found by
``find_unlisted_claims``. Pure functions; nothing here logs.
"""
from __future__ import annotations

import re

from agentbu.tools.facts import PublicFacts
from agentbu.tools.normalize import normalize

_GREETING = r"(?:hi|hello|hey|hola|dear|querido|querida|estimado|estimada)"
# A greeting that is followed by a dash and nothing (the name was left out): drop the greeting.
_EMPTY_GREETING = re.compile(rf"^\s*{_GREETING}\s*[-\u2013\u2014]+\s*", re.IGNORECASE)
_GREETING_THEN_PUNCT = re.compile(rf"^\s*{_GREETING}\s*[,!.]\s*(?=[!.,])", re.IGNORECASE)
_COMMA_BEFORE_END = re.compile(r",\s*(?=[!?.;:])")
_SPACE_BEFORE_PUNCT = re.compile(r"[ \t]+(?=[,;:!?.])")
_REPEATED_PUNCT = re.compile(r"([,;:])\s*\1+")
_PUBLIC_EN = re.compile(r"\b(?:through|via|on|using|by|at)\s+(?:our|the)\s+public\s+(?:line|contact|phone(?:\s+line)?|number)\b", re.IGNORECASE)
_PUBLIC_ES = re.compile(r"\b(?:por|a\s+trav\u00e9s\s+de|mediante|en)\s+(?:nuestra|la)\s+(?:l\u00ednea|linea|contacto)\s+p[u\u00fa]blic[ao]\b", re.IGNORECASE)
_PUBLIC_BARE = re.compile(r"\b(?:our\s+)?public\s+(?:line|contact)\b|\b(?:nuestra\s+)?l[i\u00ed]nea\s+p[u\u00fa]blica\b", re.IGNORECASE)

# What cannot be repaired: a placeholder or an empty bracket pair left in the text.
_SLOT = re.compile(r"\{\{?[^{}]*\}\}?|<[a-z_ ]{1,20}>|\[\s*\]|\(\s*\)|\[[a-z_ ]{0,20}name[a-z_ ]{0,20}\]")
_LEFT_BLANK = re.compile(rf",\s*[!?.;:]|\s,|^\s*{_GREETING}\s*[-\u2013\u2014,]\s", re.IGNORECASE)

_WEBSITE = re.compile(r"\bweb\s?site\b|\bsitio\s+web\b|\bp\u00e1gina\s+web\b|\bpagina\s+web\b|\bour\s+site\b|\bnuestro\s+sitio\b|\bvisit\s+us\s+online\b|\bonline\b|\ben\s+l\u00ednea\b|\ben\s+linea\b", re.IGNORECASE)
_EMAIL_WORD = re.compile(r"\be-?mail\b|\bcorreo\b", re.IGNORECASE)


def _contact_of(facts: PublicFacts) -> str:
    return facts.business_facts.get("phone") or facts.business_facts.get("email") or ""


def tidy_draft(text: str, facts: PublicFacts) -> str:
    """The draft without the meaningless artifacts above. It never adds a claim: the only text it adds is a public contact value."""
    text = _EMPTY_GREETING.sub("", text, count=1)
    text = _GREETING_THEN_PUNCT.sub("", text, count=1)
    text = _SPACE_BEFORE_PUNCT.sub("", text)
    text = _COMMA_BEFORE_END.sub("", text)
    text = _REPEATED_PUNCT.sub(r"\1", text)
    contact = _contact_of(facts)
    if contact:
        text = _PUBLIC_EN.sub(f"at {contact}", text)
        text = _PUBLIC_ES.sub(f"al {contact}", text)
        text = _PUBLIC_BARE.sub(contact, text)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return text


def find_slots(text: str) -> list[str]:
    """Rule names for a blank or a placeholder still in the text (``placeholder`` or ``blank``). Never the text."""
    found = []
    if _SLOT.search(text):
        found.append("placeholder")
    if _LEFT_BLANK.search(text):
        found.append("blank")
    return found


def find_unlisted_claims(text: str, facts: PublicFacts) -> list[str]:
    """``website`` or ``email`` when the text talks about one the business has not made public (no such fact, and the facts do not use the word)."""
    public = normalize(" ".join(facts.values()))
    found = []
    if "website" not in facts.business_facts and _WEBSITE.search(text) and not _WEBSITE.search(public):
        found.append("website")
    if "email" not in facts.business_facts and _EMAIL_WORD.search(text) and not _EMAIL_WORD.search(public):
        found.append("email")
    return found


__all__ = ["find_slots", "find_unlisted_claims", "tidy_draft"]
