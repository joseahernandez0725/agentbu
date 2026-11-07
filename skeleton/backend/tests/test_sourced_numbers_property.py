"""Property test: every number in post_text is covered by a retained claim (Requirements 8.3, 10.1)."""

from __future__ import annotations

from uuid import UUID, uuid4

from hypothesis import given, settings
from hypothesis import strategies as st

from contentbu.checks import NumberCoverageCheck, RuleChecker
from contentbu.schemas import RawClaim, RetainedClaim
from contentbu.services.claims import resolve_claims
from contentbu.style import load_style_pack
from contentbu.style.types import Network

_SLUG = NumberCoverageCheck.slug
_PREFIX = "Numbers not covered by a claim: "
_NET = Network(slug="n", max_length=10_000, display_name="Net")

# Small pools so numbers frequently overlap/repeat between post and claims.
_ASCII = st.sampled_from(["0", "00", "007", "1", "12", "15", "24", "99", "100", "2026", "1000000"])
_BIG = st.text(alphabet="0123456789", min_size=1, max_size=40)
# Arabic-Indic, Devanagari, fullwidth digits: matched by \d on str patterns.
_UNICODE = st.text(alphabet="٠١٢٣٤٥٦٧٨٩०१२३४५६७८९０１２３４５６７８９", min_size=1, max_size=6)
_NUMBER = st.one_of(_ASCII, _BIG, _UNICODE)
_WORD = st.sampled_from(["tax", "Form", "due", "rate", "x", "é", "ñ", "%", "$", ",", ".", "-", " ", "\n"])


@st.composite
def _text(draw):
    """Prose mixing words, standalone numbers and numbers glued to words (e.g. 'W2', '1099-NEC')."""
    parts = []
    for _ in range(draw(st.integers(0, 8))):
        kind = draw(st.sampled_from(["word", "num", "glued", "split"]))
        if kind == "word":
            parts.append(draw(_WORD))
        elif kind == "num":
            parts.append(" " + draw(_NUMBER) + " ")
        elif kind == "glued":
            parts.append(draw(_WORD) + draw(_NUMBER) + draw(_WORD))
        else:  # digits separated by punctuation: two distinct numbers
            parts.append(draw(_NUMBER) + draw(st.sampled_from([",", ".", " ", "-", "/"])) + draw(_NUMBER))
    return "".join(parts)


def _oracle_numbers(text: str) -> list[str]:
    """Maximal runs of decimal digits, found by scanning (independent of re / the SUT)."""
    runs, cur = [], []
    for ch in text:
        if ch.isdecimal():
            cur.append(ch)
        elif cur:
            runs.append("".join(cur))
            cur = []
    if cur:
        runs.append("".join(cur))
    return runs


def _oracle_uncovered(post: str, claim_texts: list[str]) -> set[str]:
    """A post number is covered iff it equals some maximal digit run of some claim."""
    claim_runs = {run for t in claim_texts for run in _oracle_numbers(t)}
    return {n for n in _oracle_numbers(post) if n not in claim_runs}


def _reason_numbers(reason: str) -> list[str]:
    assert reason.startswith(_PREFIX)
    return reason[len(_PREFIX):].split(", ")


def _assert_matches_oracle(post: str, claim_texts: list[str]) -> None:
    claims = [RetainedClaim(text=t, source_capture_id=uuid4()) for t in claim_texts]
    expected = _oracle_uncovered(post, claim_texts)

    result = NumberCoverageCheck().check(post, claims, _NET)
    assert result.check_slug == _SLUG
    assert result.passed == (not expected)
    if expected:
        listed = _reason_numbers(result.reason)
        assert len(listed) == len(set(listed))  # deduplicated
        assert set(listed) == expected
    else:
        assert not result.reason

    # Through the RuleChecker with the real professional-services checks (short post: length can't fail).
    pack = load_style_pack("professional-services")
    network = pack.network("linkedin")
    assert len(post) <= network.max_length
    report = RuleChecker(pack.deterministic_checks).check(post, claims, network)
    assert report.compliant == (not expected)
    assert [f.check_slug for f in report.failures] == ([_SLUG] if expected else [])
    if expected:
        assert set(_reason_numbers(report.failures[0].reason)) == expected


# Feature: skeleton-core, Property 5: Sourced Numbers
# **Validates: Requirements 8.3, 10.1**
@settings(max_examples=200)
@given(_text(), st.lists(_text(), max_size=4))
def test_non_compliant_iff_uncovered_numbers(post, claim_texts):
    _assert_matches_oracle(post, claim_texts)


# Feature: skeleton-core, Property 5: Sourced Numbers
# **Validates: Requirements 8.3, 10.1**
@settings(max_examples=200)
@given(st.lists(_NUMBER, min_size=1, max_size=6), st.data())
def test_post_numbers_taken_from_claims_are_covered(numbers, data):
    """Overlap/repeat case: a post built only from numbers present in claims always passes."""
    claim_texts = [f"fact {n} end" for n in numbers]
    picked = data.draw(st.lists(st.sampled_from(numbers), max_size=6))
    _assert_matches_oracle(" and ".join(picked), claim_texts)


# Feature: skeleton-core, Property 5: Sourced Numbers
# **Validates: Requirements 8.3, 10.1**
@settings(max_examples=200)
@given(
    _text(),
    st.lists(st.tuples(_text(), st.booleans()), max_size=6),
    st.lists(st.sampled_from(["", "not-a-uuid", "12345"]), min_size=6, max_size=6),
)
def test_dropped_claims_do_not_cover_numbers(post, claim_specs, bad_ids):
    valid_ids: list[UUID] = [uuid4() for _ in claim_specs]
    raw: list[RawClaim] = []
    for i, (text, is_valid) in enumerate(claim_specs):
        # Invalid ids: garbage text, or a well-formed UUID that is not a known capture.
        source = str(valid_ids[i]) if is_valid else (bad_ids[i] if i % 2 else str(uuid4()))
        raw.append(RawClaim(text=text, source_capture_id=source))

    retained, dropped = resolve_claims(raw, valid_ids)
    assert [c.text for c in retained] == [t for t, ok in claim_specs if ok]
    assert [c.text for c in dropped] == [t for t, ok in claim_specs if not ok]

    network = load_style_pack("professional-services").network("linkedin")
    report = RuleChecker(load_style_pack("professional-services").deterministic_checks).check(
        post, retained, network
    )
    # Numbers covered only by dropped claims must be reported as uncovered.
    expected = _oracle_uncovered(post, [t for t, ok in claim_specs if ok])
    assert report.compliant == (not expected)
    if expected:
        assert set(_reason_numbers(report.failures[0].reason)) == expected
        only_dropped = (
            {n for t in (c.text for c in dropped) for n in _oracle_numbers(t)}
            & set(_oracle_numbers(post))
        ) - {n for c in retained for n in _oracle_numbers(c.text)}
        assert only_dropped <= expected
