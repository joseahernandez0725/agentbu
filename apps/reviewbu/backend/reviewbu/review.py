"""What is done to the owner's input before anything else: the review is cleaned, the reviewer's name is reduced to a first name, and
the list line is made.

The review is a stranger's text. Its private items (a phone, an email, a long number) are removed with the base's ``privacy.clean``
before the model sees it and before it is stored; this module never logs.
"""
from __future__ import annotations

import re

from agentbu.privacy import clean

SUMMARY_MAX_CHARS = 120
SUMMARY_REVIEW_CHARS = 100
# A first name: letters, with an inner hyphen or apostrophe, 2 to 30 characters.
_FIRST_NAME = re.compile(r"^[^\W\d_]+(?:['\u2019-][^\W\d_]+)*$")
_NAME_WORD = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
_TRIM = ".,;:!?\"'()[]"


def clean_review(text: str) -> str:
    """The review with its private items replaced by ``[removed]`` (whitespace collapsed, cut at the base's 2000 characters)."""
    return clean(text).cleaned


def name_words(name: str | None) -> list[str]:
    """The words of a Reviewer_Name (letters only, in order)."""
    return _NAME_WORD.findall(name or "")


def first_name_of(name: str | None) -> str | None:
    """The first word of the pasted name when it is 2 to 30 letters, else ``None``. Only this word may reach the model."""
    tokens = (name or "").split()
    if not tokens:
        return None
    word = tokens[0].strip(_TRIM)
    return word if 2 <= len(word) <= 30 and _FIRST_NAME.fullmatch(word) else None


def summary_of(clean_text: str, rating: int | None) -> str:
    """One short line for the owner's list: the stars, then the start of the cleaned review (at most 120 characters)."""
    prefix = f"{rating} {'star' if rating == 1 else 'stars'}: " if rating else ""
    line = prefix + clean_text[:SUMMARY_REVIEW_CHARS].strip()
    return line[:SUMMARY_MAX_CHARS] or "review"


__all__ = ["SUMMARY_MAX_CHARS", "clean_review", "first_name_of", "name_words", "summary_of"]
