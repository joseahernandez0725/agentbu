"""OwnVoiceCheck: a claim that speaks as the owner must cite the owner's own material.

Research the owner saved (a chat answer, a page, a note with a link) is general knowledge. A sentence in the first
person ("we used...", "hicimos...") says the owner did something, so only the owner's own captures can support it:
a photo and its note, or a manual capture with no source link. The words that make a sentence first person depend on
the language, so the style pack supplies them (``first_person_words``); a pack that supplies none is not affected.

Pure, no I/O. Generic: it knows no industry.
"""
from __future__ import annotations

import re

from contentbu.checks.registry import register_check
from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckContext, CheckResult, Network


def first_person_pattern(words: tuple[str, ...]) -> re.Pattern[str] | None:
    """One case-insensitive pattern for whole words (Unicode letters count), or None when there are no words."""
    cleaned = sorted({w.strip() for w in words if w.strip()}, key=len, reverse=True)
    if not cleaned:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in cleaned) + r")(?!\w)", re.IGNORECASE)


def speaks_as_owner(text: str, words: tuple[str, ...]) -> bool:
    pattern = first_person_pattern(words)
    return bool(pattern and pattern.search(text))


class OwnVoiceCheck:
    """Fails when a retained claim uses first-person words but cites a capture that is not the owner's own.

    The claim's language is not known, so the words of every language of the post apply. The reason names each
    sentence, so the owner can rewrite it as general advice or cite their own capture. With no words in the
    context (a pack that declares none) it passes.
    """

    slug = "own_voice"
    accepts_context = True

    def check(
        self,
        post_text: str,
        claims: list[RetainedClaim],
        network: Network,
        context: CheckContext | None = None,
    ) -> CheckResult:
        if context is None or not context.first_person_words:
            return CheckResult(self.slug, passed=True)
        words = tuple(w for lang in context.languages for w in context.first_person_words.get(lang, ()))
        pattern = first_person_pattern(words)
        if pattern is None:
            return CheckResult(self.slug, passed=True)
        offending = [c for c in claims if not c.own_material and pattern.search(c.text)]
        if not offending:
            return CheckResult(self.slug, passed=True)
        listing = " ".join(f"\u201c{c.text.strip()}\u201d" for c in offending)
        return CheckResult(
            self.slug,
            passed=False,
            reason=(
                "A sentence speaks as the owner but comes from research, not from something the owner captured "
                f"about their own work: {listing} Write it as general advice, or cite your own capture."
            ),
            data={"claims": [{"text": c.text, "source_capture_id": str(c.source_capture_id)} for c in offending]},
        )


register_check(OwnVoiceCheck.slug, OwnVoiceCheck)
