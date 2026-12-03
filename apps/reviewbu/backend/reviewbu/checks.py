"""``check_reply``: the one place a reply is cleared, for a draft, for the owner's own text and for an approval.

Code steps first, all of them, so the owner sees every rule at once; then the base's ``guard_answer`` (its code layer for price and
private values, and, only when nothing above refused, its model review). The result carries Rule_Names, never text. A refused text is
never replaced by the guard's fixed sentence here: the caller shows the rules and nothing of the text.

The promise list is a phrase list, narrow on purpose, like the base's offer rules. It misses paraphrases; the model's instructions are
the first line and this list is the backstop.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from agentbu.checks import NoOfferCheck
from agentbu.privacy import MARKER, contains_private_item
from agentbu.style.types import Network
from agentbu.tools.facts import PublicFacts, public_facts
from agentbu.tools.guard import PriceReviewer, guard_answer
from agentbu.tools.normalize import normalize
from reviewbu.review import name_words
from reviewbu.tidy import find_slots, find_unlisted_claims

REPLY_MAX_CHARS = 900
# The offer check ignores the network; the type asks for one.
_NETWORK = Network(slug="reply", max_length=REPLY_MAX_CHARS, display_name="reply")

# (rule name, pattern on normalized text: lower case, no accents, apostrophes straightened).
PROMISE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern))
    for name, pattern in (
        ("guarantee", r"\bguarantee(?:s|d|ing)?\b"),
        ("money_back", r"\bmoney[ -]back\b"),
        ("refund", r"\brefund(?:s|ed|ing)?\b"),
        ("make_it_right", r"\bmake (?:it|this|that|things) right\b"),
        ("will_fix", r"\bwe(?: will|'ll| shall) (?:definitely |certainly |surely |gladly )?(?:fix|repair|replace|redo|solve)\b"),
        ("satisfaction", r"\b100 ?% ?satisf"),
        ("garantizamos", r"\bgarantiz(?:amos|ado|ada|ados|adas)\b|\bgarantizo\b"),
        ("reembolso", r"\breembols\w*\b|\bdevolucion del dinero\b|\bdevolveremos (?:tu|el|su) dinero\b"),
        ("lo_arreglamos", r"\b(?:lo|la|los|las) (?:arreglamos|reparamos|resolvemos|solucionamos)\b|\b(?:arreglaremos|repararemos|reemplazaremos|solucionaremos|resolveremos)\b"),
    )
)


@dataclass(frozen=True)
class Verdict:
    """The result of ``check_reply``. ``rules`` are Rule_Names, never text; the reply is accepted only when there are none."""

    accepted: bool
    rules: tuple[str, ...] = ()


def find_promises(text: str) -> list[str]:
    """Names of the promise rules that match (sorted, no repeats). Never the matched text."""
    folded = normalize(text).replace("\u2019", "'")
    return sorted({name for name, pattern in PROMISE_RULES if pattern.search(folded)})


def find_offer_rules(text: str) -> list[str]:
    """Names of the base's offer rules that match, through its public ``NoOfferCheck``."""
    result = NoOfferCheck().check(text, [], _NETWORK)
    return [] if result.passed else list(result.data.get("rules", ()))


def without_public_contact(text: str, facts: PublicFacts) -> str:
    """``text`` with the business's own public contact values (phone, email, website) taken out, so they are not read as private."""
    for value in facts.business_facts.values():
        if value.strip():
            text = re.sub(re.escape(value.strip()), " ", text, flags=re.IGNORECASE)
    return text


def _ascii_digits(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and unicodedata.category(c) == "Nd" else c for c in text)


def digit_runs(text: str) -> set[str]:
    """Every maximal run of digits in ``text`` (any script's digits made ASCII)."""
    return set(re.findall(r"[0-9]+", _ascii_digits(text)))


_STARS_AFTER = re.compile(r"^\s*[-\u2010-\u2015]?\s*(?:stars?\b|estrellas?\b|\u2605)", re.IGNORECASE)
_TIME_AFTER = re.compile(r"^(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?![a-z])", re.IGNORECASE)
_SENTENCE_END = ".!?\n\u00bf\u00a1"


def number_problems(text: str, facts: PublicFacts, rating: int | None) -> list[str]:
    """``number:uncovered`` for a run of digits that is neither public nor the rating; ``number:stray`` for a number alone in its
    sentence, or for the rating written outside a phrase about stars (``5 stars``, ``5-star``, ``5 estrellas``) or a time (``5 pm``)."""
    body = _ascii_digits(without_public_contact(text, facts))
    public = set().union(*(digit_runs(v) for v in facts.values())) if facts.values() else set()
    found: set[str] = set()
    for match in re.finditer(r"[0-9]+", body):
        run, after = match.group(), body[match.end() : match.end() + 14]
        start = max((body.rfind(c, 0, match.start()) for c in _SENTENCE_END), default=-1) + 1
        ends = [i for i in (body.find(c, match.end()) for c in ".!?\n") if i != -1]
        segment = body[start : min(ends) if ends else len(body)]
        is_rating = bool(rating) and run == str(rating)
        if _STARS_AFTER.match(after) and not is_rating:
            found.add("number:uncovered")  # a count of stars that is not the owner's rating
        elif not re.search(r"[^\W\d_]", segment):
            found.add("number:stray")
        elif is_rating:
            if not (_STARS_AFTER.match(after) or (run in public and _TIME_AFTER.match(after))):
                found.add("number:stray")
        elif run not in public:
            found.add("number:uncovered")
    return sorted(found)


def has_uncovered_number(text: str, facts: PublicFacts, rating: int | None) -> bool:
    """True when ``text`` has any number problem (see ``number_problems``)."""
    return bool(number_problems(text, facts, rating))


def _words(values: Iterable[str]) -> set[str]:
    return {w for v in values for w in re.findall(r"[^\W\d_]+", normalize(v))}


def uses_full_name(text: str, reviewer_name: str | None, facts: PublicFacts) -> bool:
    """True when ``text`` holds the reviewer's full name, or any word of it after the first that has three letters or more and is
    not also a word of the public facts. The first name alone is allowed."""
    words = name_words(reviewer_name)
    if len(words) < 2:
        return False
    haystack = f" {normalize(text)} "
    if f" {normalize(' '.join(words))} " in haystack:
        return True
    public = _words(facts.values())
    for word in words[1:]:
        folded = normalize(word)
        if len(folded) >= 3 and folded not in public and re.search(rf"(?<![^\W\d_]){re.escape(folded)}(?![^\W\d_])", haystack):
            return True
    return False


async def check_reply(
    text: str,
    *,
    language: str,
    profile: Any,
    rating: int | None,
    reviewer_name: str | None,
    reviewer: PriceReviewer | None,
    business_id: UUID,
    max_chars: int = REPLY_MAX_CHARS,
) -> Verdict:
    """Clear ``text`` as a reply. Code steps first and all together; the guard last, and its model review only when no code step refused."""
    facts = public_facts(profile)
    rules: list[str] = []

    if not text or not text.strip():
        rules.append("empty")
    elif len(text) > max_chars:
        rules.append("too_long")
    if MARKER in text:
        rules.append("reviewer_detail:marker")
    rules += [f"offer:{r}" for r in find_offer_rules(text)]
    rules += [f"promise:{r}" for r in find_promises(text)]
    if contains_private_item(without_public_contact(text, facts)):
        rules.append("reviewer_detail:contact")
    if uses_full_name(text, reviewer_name, facts):
        rules.append("name:full")
    rules += number_problems(text, facts, rating)
    rules += [f"slot:{r}" for r in find_slots(text)]
    rules += [f"claim:{r}" for r in find_unlisted_claims(text, facts)]

    # In "demo" mode the guard runs only its code layer (no model call): a text a code step refused costs nothing more.
    guard = await guard_answer(
        text, language=language, profile=profile, reviewer=reviewer, mode="demo" if rules else "live", business_id=business_id
    )
    if guard.refused:
        rules += list(guard.reasons)
    unique = tuple(dict.fromkeys(rules))
    return Verdict(accepted=not unique, rules=unique)


__all__ = [
    "PROMISE_RULES",
    "REPLY_MAX_CHARS",
    "Verdict",
    "check_reply",
    "digit_runs",
    "find_offer_rules",
    "find_promises",
    "has_uncovered_number",
    "number_problems",
    "uses_full_name",
    "without_public_contact",
]
