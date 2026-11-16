"""NonEmptyTextCheck: every language of a post must have text. Generic: runs for every pack, before the pack's own checks."""
from __future__ import annotations

from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckContext, CheckResult, Network


class NonEmptyTextCheck:
    """Passes iff the post has at least one language and no language's text is empty or whitespace-only. Pure, no I/O."""

    slug = "non_empty_text"
    accepts_context = True

    def check(
        self,
        post_text: str,
        claims: list[RetainedClaim],
        network: Network,
        context: CheckContext | None = None,
    ) -> CheckResult:
        texts = dict(context.texts) if context is not None else {"": post_text}
        blank = [lang for lang, text in texts.items() if not text.strip()]
        if texts and not blank:
            return CheckResult(self.slug, passed=True)
        return CheckResult(
            self.slug,
            passed=False,
            reason=(
                "The post has no text."
                if not texts
                else "The post has no text in " + ", ".join(blank or ["any language"]) + "."
            ),
            data={"languages": blank},
        )
