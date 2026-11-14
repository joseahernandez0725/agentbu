"""RequiredLinesCheck: every language's text must contain each Required_Line the industry's rules demand."""

from __future__ import annotations

from contentbu.checks.registry import register_check
from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckContext, CheckResult, Network


class RequiredLinesCheck:
    """For each language and each Required_Line the text must contain the line exactly (case-sensitive).

    Generic: it knows no industry. With no Required_Lines and no rule data error it passes, so a pack that
    lists it without declaring lines is unaffected. When the lines could not be derived (invalid rule data)
    it fails with ``rule_data_error`` naming the field, which blocks approval. Pure, no I/O.
    """

    slug = "required_lines"
    accepts_context = True

    def check(
        self,
        post_text: str,
        claims: list[RetainedClaim],
        network: Network,
        context: CheckContext | None = None,
    ) -> CheckResult:
        if context is None:
            return CheckResult(self.slug, passed=True)
        if context.rule_data_error is not None:
            return CheckResult(
                self.slug,
                passed=False,
                reason=f"A required line cannot be built: the business data '{context.rule_data_error}' is missing or invalid.",
                data={"rule_data_error": context.rule_data_error, "missing": []},
            )
        missing = [
            {"language": lang, "line": line}
            for lang in context.languages
            for line in context.required_lines
            if line not in context.texts.get(lang, "")
        ]
        if not missing:
            return CheckResult(self.slug, passed=True)
        listing = "; ".join(f"{m['language']}: {m['line']}" for m in missing)
        return CheckResult(
            self.slug,
            passed=False,
            reason=f"Required line missing ({listing})",
            data={"missing": missing},
        )


register_check(RequiredLinesCheck.slug, RequiredLinesCheck)
