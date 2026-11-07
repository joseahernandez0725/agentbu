"""Example tests for LengthLimitCheck (Requirements 9.1, 9.2, 10.1)."""

from contentbu.checks import LengthLimitCheck, get_check
from contentbu.style.types import DeterministicCheck, Network

X = Network(slug="x", max_length=280, display_name="X")


def test_exact_limit_passes():
    result = LengthLimitCheck().check("a" * 280, [], X)
    assert result.passed is True
    assert result.check_slug == "length_limit"
    assert result.reason is None


def test_one_over_limit_fails_with_reason():
    result = LengthLimitCheck().check("a" * 281, [], X)
    assert result.passed is False
    assert "281" in result.reason and "280" in result.reason


def test_registry_resolves_length_limit():
    check = get_check("length_limit")
    assert isinstance(check, LengthLimitCheck)
    assert isinstance(check, DeterministicCheck)
