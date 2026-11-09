"""NumberCoverageCheck: every number in a post must appear in a retained claim's text."""

from __future__ import annotations

import re

from contentbu.checks.registry import register_check
from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckResult, Network

# A "number" is a maximal run of digits, as matched by ``\d+``. Note that in Python 3
# ``str`` patterns, ``\d`` also matches Unicode decimal digits (e.g. Arabic-Indic "٣").
# The same regex is applied to the post and to the claims, so the comparison is
# consistent: a number is covered iff the identical digit string occurs in a claim.
# Digit sequences are compared verbatim (no int conversion: "05" != "5", "1,000" is "1" and "000").
_NUMBER_RE = re.compile(r"\d+")


class NumberCoverageCheck:
    """Passes iff every digit sequence in ``post_text`` appears in some retained claim's text.

    Pure, no I/O.
    """

    slug = "number_coverage"

    def check(self, post_text: str, claims: list[RetainedClaim], network: Network) -> CheckResult:
        covered: set[str] = set()
        for claim in claims:
            covered.update(_NUMBER_RE.findall(claim.text))

        # Deduplicated, in order of first appearance in the post (deterministic).
        uncovered = [n for n in dict.fromkeys(_NUMBER_RE.findall(post_text)) if n not in covered]
        if not uncovered:
            return CheckResult(self.slug, passed=True)
        return CheckResult(
            self.slug,
            passed=False,
            reason=f"Numbers not covered by a claim: {', '.join(uncovered)}",
            data={"numbers": uncovered},
        )


register_check(NumberCoverageCheck.slug, NumberCoverageCheck)
