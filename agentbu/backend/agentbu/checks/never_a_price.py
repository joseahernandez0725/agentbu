"""NeverAPriceCheck: an answer must not state or imply a price (layer 1, code).

Any app can turn it on by declaring the slug ``never_a_price``. It ignores the network (an answer to a customer has none).
The check fails with the rules that matched, never with the text, so a refused answer is not stored by accident.
Generic: it knows no industry.
"""
from __future__ import annotations

from agentbu.checks.registry import register_check
from agentbu.schemas import RetainedClaim
from agentbu.style.types import CheckResult, Network
from agentbu.tools.prices import find_prices


class NeverAPriceCheck:
    slug = "never_a_price"

    def check(self, post_text: str, claims: list[RetainedClaim], network: Network) -> CheckResult:
        matches = find_prices(post_text)
        if not matches:
            return CheckResult(self.slug, passed=True)
        rules = sorted({m.rule for m in matches})
        return CheckResult(
            self.slug,
            passed=False,
            reason="The text states or implies a price.",
            data={"rules": rules, "count": len(matches)},
        )


register_check(NeverAPriceCheck.slug, NeverAPriceCheck)
