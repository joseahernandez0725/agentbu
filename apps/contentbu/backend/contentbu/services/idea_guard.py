"""Idea number guard: an idea may only contain numbers that its capture contains.

A real check showed the idea generator inventing a year ("2025") that no capture
contained. The guard is deterministic code, so it holds for any model and any channel
(capture spec, Requirement 12):

* :func:`invented_numbers` lists digit sequences of the idea's title and summary that
  appear in none of the allowed texts (the capture's content and the titles of its source
  links; URLs are not text the owner read, so they do not count).
* :func:`fallback_idea` builds a safe idea from the capture's first line when two
  attempts both fail.

Digit sequences are compared verbatim (``\\d+``), exactly like ``NumberCoverageCheck``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from contentbu.components.protocols import IdeaConcept
from contentbu.schemas import clip_title

_NUMBER_RE = re.compile(r"\d+")

SEARCH_QUERY_PREFIX = "Research: "
EMPTY_CAPTURE_TITLE = "Saved capture"


def invented_numbers(idea: IdeaConcept, allowed_texts: Iterable[str]) -> list[str]:
    """Digit sequences in the idea's title or summary that no allowed text contains."""
    allowed: set[str] = set()
    for text in allowed_texts:
        allowed.update(_NUMBER_RE.findall(text))
    found = _NUMBER_RE.findall(f"{idea.title}\n{idea.summary}")
    return [n for n in dict.fromkeys(found) if n not in allowed]


def first_line(content: str) -> str:
    for line in content.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def fallback_idea(content: str, *, search_query: bool = False) -> IdeaConcept:
    """Title from the capture's first line (at most 80 characters), empty summary."""
    line = first_line(content) or EMPTY_CAPTURE_TITLE
    title = clip_title(f"{SEARCH_QUERY_PREFIX}{line}" if search_query else line)
    # Clipping can cut a number in half; a half number is not a number of the capture.
    allowed = set(_NUMBER_RE.findall(content))
    title = _NUMBER_RE.sub(lambda m: m.group(0) if m.group(0) in allowed else "", title)
    return IdeaConcept(title=" ".join(title.split()) or EMPTY_CAPTURE_TITLE, summary="")


__all__ = [
    "EMPTY_CAPTURE_TITLE",
    "SEARCH_QUERY_PREFIX",
    "fallback_idea",
    "first_line",
    "invented_numbers",
]
