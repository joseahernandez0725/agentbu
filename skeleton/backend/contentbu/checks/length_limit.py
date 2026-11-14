"""LengthLimitCheck: a post must not exceed its network's character limit."""

from __future__ import annotations

from contentbu.checks.registry import register_check
from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckContext, CheckResult, Network


class LengthLimitCheck:
    """Passes iff ``len(post_text) <= network.max_length``. Pure, no I/O.

    ``post_text`` is the Caption. With a context of several languages the failure data also carries ``parts``: the length of
    each language's text. A single-language post gives exactly the old result.
    """

    slug = "length_limit"
    accepts_context = True

    def check(
        self,
        post_text: str,
        claims: list[RetainedClaim],
        network: Network,
        context: CheckContext | None = None,
    ) -> CheckResult:
        length = len(post_text)
        if length <= network.max_length:
            return CheckResult(self.slug, passed=True)
        data: dict[str, object] = {
            "length": length,
            "max_length": network.max_length,
            "network": network.display_name,
        }
        if context is not None and len(context.languages) > 1:
            data["parts"] = {lang: len(text) for lang, text in context.texts.items()}
        return CheckResult(
            self.slug,
            passed=False,
            reason=(
                f"Post is {length} characters, exceeding the {network.max_length}-character "
                f"limit for {network.display_name} ({length - network.max_length} over)."
            ),
            data=data,
        )


register_check(LengthLimitCheck.slug, LengthLimitCheck)
