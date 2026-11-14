"""RuleChecker: runs the style pack's deterministic checks and aggregates the result."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckContext, CheckResult, DeterministicCheck, Network


@dataclass(frozen=True)
class DeterministicReport:
    """Aggregate of all deterministic checks. ``compliant`` iff every check passed."""

    compliant: bool
    failures: tuple[CheckResult, ...] = ()


def non_compliance_reason(report: DeterministicReport) -> str | None:
    """Join failure reasons for storage; ``None`` when the report is compliant."""
    if report.compliant:
        return None
    return "; ".join(f"{f.check_slug}: {f.reason or 'failed'}" for f in report.failures)


def failed_checks_payload(report: DeterministicReport) -> list[dict[str, Any]]:
    """The report's failures as JSON-ready ``{"check", "reason", "data"}`` dicts (stored on the post)."""
    return [
        {"check": f.check_slug, "reason": f.reason or "", "data": dict(f.data)}
        for f in report.failures
    ]


class RuleChecker:
    """Pure, deterministic, synchronous gate over a list of DeterministicChecks."""

    def __init__(self, checks: Sequence[DeterministicCheck]) -> None:
        self._checks = tuple(checks)

    def check(
        self,
        post_text: str,
        claims: list[RetainedClaim],
        network: Network,
        context: CheckContext | None = None,
    ) -> DeterministicReport:
        """Run every check. ``context`` goes only to checks with ``accepts_context = True``, so a check
        written for the old three-argument signature keeps working."""
        results = []
        for check in self._checks:
            if getattr(check, "accepts_context", False):
                results.append(check.check(post_text, claims, network, context))  # type: ignore[call-arg]
            else:
                results.append(check.check(post_text, claims, network))
        failures = tuple(r for r in results if not r.passed)
        return DeterministicReport(compliant=not failures, failures=failures)
