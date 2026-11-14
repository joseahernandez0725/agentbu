"""NumberCoverageCheck: every number in a post must appear in a verified retained claim's text."""

from __future__ import annotations

import re

from contentbu.checks.registry import register_check
from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckContext, CheckResult, Network

# A "number" is reported **as written**: an optional currency sign, digit groups joined by ``.`` or ``,``
# (a separator must be followed by a digit, so a sentence-ending period is not part of the number), and an
# optional percent sign: ``$1,000``, ``2.5``, ``15%``. A written number is covered only if **all** of its
# digit runs (``\d+``, which in Python 3 also matches Unicode decimal digits) occur in a verified claim.
# Digit runs are compared verbatim (no int conversion): ``05`` != ``5``, and ``1,200`` matches ``1.200``
# (both are the runs ``1`` and ``200``), so a Spanish and an English text may write the same number.
_WRITTEN_RE = re.compile(r"[$\u20ac\u00a3]?\d+(?:[.,]\d+)*%?")
_DIGITS_RE = re.compile(r"\d+")


def written_numbers(text: str) -> list[str]:
    """Numbers as written in ``text``, in order of first appearance, deduplicated."""
    return list(dict.fromkeys(_WRITTEN_RE.findall(text)))


def _remove_exact(text: str, fact: str) -> str:
    """Replace each exact occurrence of ``fact`` with a space. An occurrence that touches a digit on a side
    where the fact itself starts or ends with a digit is part of a longer number, so it stays and is checked."""
    if not fact:
        return text
    before = r"(?<!\d)" if fact[0].isdigit() else ""
    after = r"(?!\d)" if fact[-1].isdigit() else ""
    return re.sub(before + re.escape(fact) + after, " ", text)
def _runs(written: str) -> list[str]:
    return _DIGITS_RE.findall(written)


class NumberCoverageCheck:
    """Passes iff every written number in ``post_text`` has all its digit runs in a *verified* retained claim.

    A claim whose capture is unverified (no source link) does not cover anything: a
    model answering from memory must not be able to put an unchecked number on a post
    (capture spec, Requirement 11). Each Required_Line of the context (for example a license line) is
    removed from the post before scanning, because its digits are the business's own data, not a claim. The
    same goes for an exact occurrence of a stored business fact (phone, website, email); any other number
    needs a verified claim.
    Pure, no I/O.
    """

    slug = "number_coverage"
    accepts_context = True

    def check(
        self,
        post_text: str,
        claims: list[RetainedClaim],
        network: Network,
        context: CheckContext | None = None,
    ) -> CheckResult:
        covered: set[str] = set()
        unverified: set[str] = set()
        for claim in claims:
            runs = _DIGITS_RE.findall(claim.text)
            (covered if claim.verified else unverified).update(runs)
        text = post_text
        if context is not None:
            for line in context.required_lines:
                text = text.replace(line, " ")
            for fact in context.business_facts:
                text = _remove_exact(text, fact)
        uncovered = [n for n in written_numbers(text) if not all(r in covered for r in _runs(n))]
        if not uncovered:
            return CheckResult(self.slug, passed=True)
        only_unverified = [
            n for n in uncovered if all(r in covered or r in unverified for r in _runs(n))
        ]
        reason = f"Numbers not covered by a claim: {', '.join(uncovered)}"
        data: dict[str, object] = {"numbers": uncovered}
        if only_unverified:
            reason += f" (only found in captures with no source: {', '.join(only_unverified)})"
            data["unverified_numbers"] = only_unverified
        return CheckResult(self.slug, passed=False, reason=reason, data=data)


register_check(NumberCoverageCheck.slug, NumberCoverageCheck)
