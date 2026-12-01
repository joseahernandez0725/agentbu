"""Property test: no post exceeds its network's length limit (Requirements 7.3, 9.1, 9.2, 10.1)."""

from __future__ import annotations

from uuid import uuid4

from hypothesis import given
from hypothesis import strategies as st

from agentbu.checks import LengthLimitCheck, RuleChecker
from agentbu.schemas import RetainedClaim
from contentbu.pack import load_style_pack
from agentbu.style.types import Network

_LENGTH = LengthLimitCheck.slug

# Unicode text, including combining/multi-codepoint sequences and the empty string.
_MULTI_CODEPOINT = st.sampled_from(["é", "👨‍👩‍👧", "🇪🇸", "ñ", "👍🏽", "a\u0301"])
_TEXT = st.one_of(
    st.text(max_size=400),
    st.lists(st.one_of(st.characters(), _MULTI_CODEPOINT), max_size=400).map("".join),
)
# Text with no decimal digits, so NumberCoverageCheck (\d+) can never fail.
_NO_DIGITS = st.lists(
    st.one_of(st.characters(exclude_categories=("Nd", "Cs")), _MULTI_CODEPOINT), max_size=3500
).map("".join)


@st.composite
def _text_and_network(draw):
    """A post and a network whose limit often sits at or next to the post length."""
    text = draw(_TEXT)
    mode = draw(st.sampled_from(["boundary", "random"]))
    if mode == "boundary":
        max_length = max(1, len(text) + draw(st.integers(-2, 2)))
    else:
        max_length = draw(st.integers(1, 500))
    return text, Network(slug="n", max_length=max_length, display_name="Net")


def _assert_length_semantics(text: str, network: Network, checks) -> None:
    over = len(text) > network.max_length
    result = LengthLimitCheck().check(text, [], network)
    assert result.check_slug == _LENGTH
    assert result.passed == (len(text) <= network.max_length)
    if not result.passed:
        assert result.reason
    report = RuleChecker(checks).check(text, [], network)
    assert report.compliant == (not report.failures)
    assert (_LENGTH in [f.check_slug for f in report.failures]) == over
    assert all(f.reason for f in report.failures)


# Feature: skeleton-core, Property 3: Network Length Limit
# **Validates: Requirements 7.3, 9.1, 9.2, 10.1**
@given(_text_and_network())
def test_length_check_matches_limit_for_any_network(case):
    text, network = case
    _assert_length_semantics(text, network, [LengthLimitCheck()])
    report = RuleChecker([LengthLimitCheck()]).check(text, [], network)
    assert report.compliant == (len(text) <= network.max_length)


# Feature: skeleton-core, Property 3: Network Length Limit
# **Validates: Requirements 7.3, 9.1, 9.2, 10.1**
@given(
    st.sampled_from(["x", "linkedin"]),
    _NO_DIGITS,
    st.sampled_from([-1, 0, 1]),
    st.booleans(),
    st.data(),
)
def test_professional_services_pack_networks_enforce_limit(slug, base, delta, at_boundary, data):
    pack = load_style_pack("professional-services")
    network = pack.network(slug)
    assert network.max_length == {"x": 280, "linkedin": 3000}[slug]

    if at_boundary:
        # Force the length to sit right at the limit (-1, 0, +1).
        filler = data.draw(st.sampled_from(["a", "é", "ñ", "😀"]))
        text = filler * (network.max_length + delta)
    else:
        text = base
    claims = [RetainedClaim(text="no numbers here", source_capture_id=uuid4())]

    report = RuleChecker(pack.deterministic_checks).check(text, claims, network)
    over = len(text) > network.max_length
    assert (_LENGTH in [f.check_slug for f in report.failures]) == over
    # Only length can fail: the text has no digits, so number coverage always passes.
    # (a currency sign in the random text may also fail "never_a_price"; that is not what this test is about)
    others = [f for f in report.failures if f.check_slug != "never_a_price"]
    assert (not others) == (not over)
    assert all(f.check_slug == _LENGTH for f in others)
    assert all(f.reason for f in report.failures)
