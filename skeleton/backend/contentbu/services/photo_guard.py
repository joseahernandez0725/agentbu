"""The description guard: model output about a photo is untrusted until deterministic code has filtered it.

Two rules, both pure:

* **Digits (strict).** Every digit run in the description must appear in the owner's note.
* **Capitalized words.** A token of two or more letters whose first letter is uppercase (``HVAC`` counts), that is
  not the first token of its sentence, must appear in the note (case-insensitive) or be one of the pack's
  ``trade_terms``. Unicode letters count (``Hayward``, ``Peña``).

``strip_sentences`` removes every sentence holding a violation. ``describe_honestly`` runs the describer at most
twice: a second try names the violations, and what still violates is stripped.
"""
from __future__ import annotations

import re
from collections.abc import Collection, Iterable

from contentbu.components.vision import PhotoDescriber

_DIGITS_RE = re.compile(r"\d+")
_WORD_RE = re.compile(r"[^\W\d_]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s and s.strip()]


def _sentence_violations(sentence: str, note_digits: set[str], allowed_words: set[str]) -> list[str]:
    found = [run for run in _DIGITS_RE.findall(sentence) if run not in note_digits]
    for index, match in enumerate(_WORD_RE.finditer(sentence)):
        word = match.group()
        if index == 0 or len(word) < 2 or not word[0].isupper():
            continue
        if word.lower() not in allowed_words:
            found.append(word)
    return found


def _allowed(note: str, trade_terms: Iterable[str]) -> tuple[set[str], set[str]]:
    note_digits = set(_DIGITS_RE.findall(note))
    allowed_words = {w.lower() for w in _WORD_RE.findall(note)} | {t.lower() for t in trade_terms}
    return note_digits, allowed_words


def description_violations(description: str, note: str, trade_terms: Collection[str]) -> list[str]:
    """Digit runs and capitalized words of ``description`` that neither the note nor the trade terms allow, in order."""
    note_digits, allowed_words = _allowed(note, trade_terms)
    out: list[str] = []
    for sentence in _sentences(description):
        for violation in _sentence_violations(sentence, note_digits, allowed_words):
            if violation not in out:
                out.append(violation)
    return out


def strip_sentences(description: str, violations: Collection[str]) -> str:
    """The description without the sentences that contain any of ``violations`` (one sentence per line)."""
    bad = set(violations)
    kept: list[str] = []
    for sentence in _sentences(description):
        tokens = set(_DIGITS_RE.findall(sentence))
        tokens |= {
            m.group()
            for i, m in enumerate(_WORD_RE.finditer(sentence))
            if i > 0 and len(m.group()) >= 2 and m.group()[0].isupper()
        }
        if not tokens & bad:
            kept.append(sentence)
    return "\n".join(kept)


async def describe_honestly(
    describer: PhotoDescriber, jpeg: bytes, note: str, trade_terms: Collection[str]
) -> str:
    """Describe, filter, retry once naming the violations, then strip. At most two describer calls."""
    description = await describer.describe(jpeg, note)
    violations = description_violations(description, note, trade_terms)
    if violations:
        description = await describer.describe(jpeg, note, avoid_terms=tuple(violations))
        violations = description_violations(description, note, trade_terms)
        if violations:
            description = strip_sentences(description, violations)
    return description.strip()


__all__ = ["describe_honestly", "description_violations", "strip_sentences"]
