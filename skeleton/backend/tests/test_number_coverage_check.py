"""Example tests for NumberCoverageCheck (Requirements 8.3, 10.1)."""

from uuid import uuid4

from contentbu.checks import NumberCoverageCheck, get_check
from contentbu.schemas import RetainedClaim
from contentbu.style.types import DeterministicCheck, Network

X = Network(slug="x", display_name="X", max_length=280)


def _claims(*texts: str) -> list[RetainedClaim]:
    return [RetainedClaim(text=t, source_capture_id=uuid4()) for t in texts]


def test_no_numbers_passes():
    result = NumberCoverageCheck().check("No digits here.", [], X)
    assert result.passed is True
    assert result.check_slug == "number_coverage"
    assert result.reason is None


def test_all_numbers_covered_passes():
    claims = _claims("The deadline is April 15.", "Rate is 24 percent.")
    assert NumberCoverageCheck().check("Due 15 April, rate 24.", claims, X).passed is True


def test_partially_uncovered_lists_only_uncovered_in_first_appearance_order():
    claims = _claims("Rate is 24 percent.")
    result = NumberCoverageCheck().check("Save 99 now, 24 is the rate, also 7 and 99.", claims, X)
    assert result.passed is False
    assert result.reason == "Numbers not covered by a claim: 99, 7"


def test_number_only_in_claim_is_fine():
    claims = _claims("There are 12 forms and 3 deadlines.")
    assert NumberCoverageCheck().check("Know your forms.", claims, X).passed is True


def test_duplicates_in_post_reported_once():
    result = NumberCoverageCheck().check("42 and 42 and 42", [], X)
    assert result.passed is False
    assert result.reason.count("42") == 1


def test_digit_sequences_compared_verbatim():
    # "1,000" splits into "1" and "000"; "05" is not "5".
    assert NumberCoverageCheck().check("05", _claims("5"), X).passed is False
    assert NumberCoverageCheck().check("1,000", _claims("1,000"), X).passed is True


def test_registry_resolves_number_coverage():
    check = get_check("number_coverage")
    assert isinstance(check, NumberCoverageCheck)
    assert isinstance(check, DeterministicCheck)
