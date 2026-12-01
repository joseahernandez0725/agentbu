"""Example tests for RuleChecker (Requirements 7.5, 10.1, 10.2)."""

from dataclasses import FrozenInstanceError
from uuid import uuid4

import pytest

from agentbu.checks import DeterministicReport, RuleChecker, non_compliance_reason
from agentbu.schemas import RetainedClaim
from contentbu.pack import load_style_pack
from agentbu.style.types import CheckResult, Network

X = Network(slug="x", max_length=280, display_name="X")


class Stub:
    def __init__(self, slug: str, passed: bool, reason: str | None = None) -> None:
        self.slug = slug
        self._result = CheckResult(slug, passed, reason)

    def check(self, post_text, claims, network):
        return self._result


def test_all_pass_is_compliant():
    report = RuleChecker([Stub("a", True), Stub("b", True)]).check("hi", [], X)
    assert report.compliant is True
    assert report.failures == ()
    assert non_compliance_reason(report) is None


def test_one_failure_is_non_compliant_with_reason():
    report = RuleChecker([Stub("a", True), Stub("b", False, "too long")]).check("hi", [], X)
    assert report.compliant is False
    assert [f.check_slug for f in report.failures] == ["b"]
    assert report.failures[0].reason == "too long"
    assert non_compliance_reason(report) == "b: too long"


def test_both_fail_in_check_order():
    report = RuleChecker([Stub("first", False, "r1"), Stub("second", False, "r2")]).check("hi", [], X)
    assert [f.check_slug for f in report.failures] == ["first", "second"]
    assert non_compliance_reason(report) == "first: r1; second: r2"


def test_empty_checks_is_compliant():
    assert RuleChecker([]).check("anything", [], X) == DeterministicReport(True, ())


def test_report_is_frozen():
    with pytest.raises(FrozenInstanceError):
        RuleChecker([]).check("x", [], X).compliant = False  # type: ignore[misc]


def test_inputs_not_mutated():
    claims = [RetainedClaim(text="c", source_capture_id=uuid4())]
    snapshot = list(claims)
    RuleChecker([Stub("a", True)]).check("t", claims, X)
    assert claims == snapshot


def test_professional_services_real_checks():
    pack = load_style_pack("professional-services")
    checker = RuleChecker(pack.deterministic_checks)
    linkedin = pack.network("linkedin")
    ok_claims = [RetainedClaim(text="Inflation reached 5%", source_capture_id=uuid4())]

    good = checker.check("Inflation reached 5% today.", ok_claims, linkedin)
    assert good.compliant is True

    # Uncovered number only -> number_coverage fails.
    uncovered = checker.check("Inflation reached 7% today.", ok_claims, linkedin)
    assert uncovered.compliant is False
    assert [f.check_slug for f in uncovered.failures] == ["number_coverage"]

    # Too long and an uncovered number -> both fail, in pack order.
    both = checker.check("9" + "a" * linkedin.max_length, [], linkedin)
    assert both.compliant is False
    assert {f.check_slug for f in both.failures} == {"length_limit", "number_coverage"}
    assert non_compliance_reason(both) is not None


# -- context (construction spec) ------------------------------------------------------------------------
def test_context_reaches_only_checks_that_accept_it():
    from agentbu.checks import RuleChecker
    from agentbu.schemas import RetainedClaim  # noqa: F401
    from agentbu.style.types import CheckContext, CheckResult, Network

    seen = {}

    class Old:  # written for the three-argument signature
        slug = "old"

        def check(self, post_text, claims, network):
            seen["old"] = True
            return CheckResult(self.slug, passed=True)

    class New:
        slug = "new"
        accepts_context = True

        def check(self, post_text, claims, network, context=None):
            seen["new"] = context
            return CheckResult(self.slug, passed=False, reason="no")

    ctx = CheckContext({"en": "t"}, ("en",), ())
    report = RuleChecker([Old(), New()]).check("t", [], Network("n", 10, "N"), ctx)
    assert seen == {"old": True, "new": ctx}
    assert not report.compliant and [f.check_slug for f in report.failures] == ["new"]
    # Without a context the new check gets None.
    RuleChecker([New()]).check("t", [], Network("n", 10, "N"))
    assert seen["new"] is None
