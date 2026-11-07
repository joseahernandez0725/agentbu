"""RuleChecker: runs the style pack's deterministic checks and aggregates the result."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from contentbu.schemas import RetainedClaim
from contentbu.style.types import CheckResult, DeterministicCheck, Network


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


class RuleChecker:
    """Pure, deterministic, synchronous gate over a list of DeterministicChecks."""

    def __init__(self, checks: Sequence[DeterministicCheck]) -> None:
        self._checks = tuple(checks)

    def check(
        self, post_text: str, claims: list[RetainedClaim], network: Network
    ) -> DeterministicReport:
        failures = tuple(
            result
            for result in (c.check(post_text, claims, network) for c in self._checks)
            if not result.passed
        )
        return DeterministicReport(compliant=not failures, failures=failures)
