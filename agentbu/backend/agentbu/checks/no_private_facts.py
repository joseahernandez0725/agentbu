"""NoPrivateFactsCheck: an answer to a stranger must not contain private text of the business.

The private text and the public strings arrive in the check context (``private_values``, ``public_values``). The check fails
with the profile field names, never the values. With no private values in the context it passes. Generic.
"""
from __future__ import annotations

from agentbu.checks.registry import register_check
from agentbu.schemas import RetainedClaim
from agentbu.style.types import CheckContext, CheckResult, Network
from agentbu.tools.facts import find_leaks


class NoPrivateFactsCheck:
    slug = "no_private_facts"
    accepts_context = True

    def check(
        self,
        post_text: str,
        claims: list[RetainedClaim],
        network: Network,
        context: CheckContext | None = None,
    ) -> CheckResult:
        if context is None or not context.private_values:
            return CheckResult(self.slug, passed=True)
        fields = find_leaks(post_text, context.private_values, context.public_values)
        if not fields:
            return CheckResult(self.slug, passed=True)
        return CheckResult(
            self.slug,
            passed=False,
            reason="The text contains private information of the business.",
            data={"fields": sorted(set(fields))},
        )


register_check(NoPrivateFactsCheck.slug, NoPrivateFactsCheck)
