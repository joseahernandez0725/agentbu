"""LengthLimitCheck: a post must not exceed its network's character limit."""

from __future__ import annotations

from contentbu.checks.registry import register_check
from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckResult, Network


class LengthLimitCheck:
    """Passes iff ``len(post_text) <= network.max_length``. Pure, no I/O."""

    slug = "length_limit"

    def check(self, post_text: str, claims: list[RetainedClaim], network: Network) -> CheckResult:
        length = len(post_text)
        if length <= network.max_length:
            return CheckResult(self.slug, passed=True)
        return CheckResult(
            self.slug,
            passed=False,
            reason=(
                f"Post is {length} characters, exceeding the {network.max_length}-character "
                f"limit for {network.display_name} ({length - network.max_length} over)."
            ),
            data={
                "length": length,
                "max_length": network.max_length,
                "network": network.display_name,
            },
        )


register_check(LengthLimitCheck.slug, LengthLimitCheck)
