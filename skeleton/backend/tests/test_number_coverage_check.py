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


# -- numbers as written (construction spec, Requirement 12) ----------------------------------------------


def _uncovered(post: str, *claim_texts: str) -> list[str]:
    result = NumberCoverageCheck().check(post, _claims(*claim_texts), X)
    return [] if result.passed else list(result.data["numbers"])


def test_written_currency_number_is_reported_whole():
    assert _uncovered("A rebate of $1,000 applies.") == ["$1,000"]


def test_written_number_is_covered_when_all_digit_runs_are():
    assert _uncovered("A rebate of $1,000 applies.", "The rebate is 1,000 dollars.") == []
    assert _uncovered("A rebate of $1,000 applies.", "Only 1 is stated.") == ["$1,000"]


def test_decimal_and_percent_are_one_number():
    assert _uncovered("Efficiency of 2.5 and 15% saved.") == ["2.5", "15%"]
    assert _uncovered("Efficiency of 2.5 and 15% saved.", "2.5 and 15 here") == []


def test_english_and_spanish_thousands_match():
    assert _uncovered("Cuesta 1.200 dólares.", "The price is 1,200.") == []
    assert _uncovered("It costs 1,200 dollars.", "El precio es 1.200.") == []


def test_leading_zero_is_not_the_same_number():
    assert _uncovered("Room 05.", "Room 5 only.") == ["05"]


def test_number_at_the_end_of_a_sentence_excludes_the_period():
    assert _uncovered("We finished in 15. Then 20.", "15 days") == ["20"]


def test_required_line_digits_are_exempt_with_a_context():
    from contentbu.style.types import CheckContext

    line = "CSLB Lic. #0000000"
    ctx = CheckContext({"en": f"Hi. {line}"}, ("en",), (line,))
    result = NumberCoverageCheck().check(f"Hi. {line}", [], X, ctx)
    assert result.passed is True
    # Without the exemption the same text fails.
    assert NumberCoverageCheck().check(f"Hi. {line}", [], X).passed is False
