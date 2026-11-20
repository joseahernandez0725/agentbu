"""Unit tests (no database) for origin rules, the idea guard, claim trust, dates, time zone."""

from __future__ import annotations

import datetime as dt
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agentbu.checks import NumberCoverageCheck
from contentbu.components.protocols import IdeaConcept
from agentbu.origin import (
    CaptureOrigin,
    CaptureTooLargeError,
    InvalidOriginError,
    SourceLink,
    check_content_size,
    compute_verified,
    is_search_query,
    normalize_origin,
    validate_url,
    verified_for,
)
from agentbu.schemas import ProfileFields, RetainedClaim
from contentbu.schemas import RawClaim
from contentbu.claims import (
    SEARCH_QUERY_REASON,
    UNRESOLVED_SOURCE_REASON,
    resolve_claims,
    resolve_claims_detailed,
)
from contentbu.services.idea_guard import fallback_idea, invented_numbers
from agentbu.style.types import Network
from agentbu.timeutil import today_in, validate_timezone

NOW = dt.datetime(2026, 11, 8, 12, 0, tzinfo=dt.UTC)
NETWORK = Network(slug="x", display_name="X", max_length=280)


# -- URLs ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    ["http://a.com", "https://www.irs.gov/pub/irs-pdf/f1040es.pdf?x=1#top", "HTTPS://A.COM/x"],
)
def test_valid_urls_are_returned_unchanged(url):
    assert validate_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "",
        "javascript:alert(1)",
        "data:text/html,<b>x</b>",
        "file:///etc/passwd",
        "ftp://a.com/x",
        "//a.com/x",
        "a.com",
        "https://",
        "https://user:pw@a.com/",
        "https://user@a.com/",
        "https://a .com",
        "https://a.com/\n",
        "https://a.com:99999/",
        "https://" + "a" * 2050,
    ],
)
def test_unsafe_urls_are_rejected(url):
    with pytest.raises(InvalidOriginError):
        validate_url(url)


# -- normalize_origin ---------------------------------------------------------


def test_defaults_are_a_manual_origin_stamped_with_now():
    out = normalize_origin(CaptureOrigin(), NOW)
    assert (out.source_type, out.source_url, out.origin_app, out.sources) == ("manual", "", "", ())
    assert out.captured_at == NOW


def test_future_captured_at_is_clamped_and_past_is_kept():
    future = normalize_origin(CaptureOrigin(captured_at=NOW + dt.timedelta(days=3)), NOW)
    assert future.captured_at == NOW
    past = NOW - dt.timedelta(days=2)
    assert normalize_origin(CaptureOrigin(captured_at=past), NOW).captured_at == past
    naive = dt.datetime(2026, 11, 1, 9, 0)
    assert normalize_origin(CaptureOrigin(captured_at=naive), NOW).captured_at.tzinfo is not None


def test_first_source_is_copied_to_source_url_and_title():
    origin = CaptureOrigin(
        source_type="mcp",
        source_url="https://ignored.example/",
        source_title="ignored",
        sources=(SourceLink("https://irs.gov/a", "IRS A"), SourceLink("https://irs.gov/b")),
    )
    out = normalize_origin(origin, NOW)
    assert (out.source_url, out.source_title) == ("https://irs.gov/a", "IRS A")
    assert out.sources[0].url == out.source_url


def test_lone_source_url_becomes_the_first_source():
    out = normalize_origin(
        CaptureOrigin(source_type="extension", source_url="https://a.com/p", source_title="T"), NOW
    )
    assert out.sources == (SourceLink("https://a.com/p", "T"),)


def test_unknown_channel_and_oversized_fields_are_rejected():
    with pytest.raises(InvalidOriginError):
        normalize_origin(CaptureOrigin(source_type="sms"), NOW)
    with pytest.raises(InvalidOriginError):
        normalize_origin(CaptureOrigin(origin_app="x" * 101), NOW)
    with pytest.raises(InvalidOriginError):
        normalize_origin(
            CaptureOrigin(sources=(SourceLink("https://a.com", "t" * 301),)), NOW
        )


def test_source_and_content_caps_at_the_boundary():
    ten = tuple(SourceLink(f"https://a.com/{i}") for i in range(10))
    assert len(normalize_origin(CaptureOrigin(source_type="mcp", sources=ten), NOW).sources) == 10
    with pytest.raises(CaptureTooLargeError):
        normalize_origin(
            CaptureOrigin(source_type="mcp", sources=ten + (SourceLink("https://a.com/x"),)), NOW
        )
    check_content_size("x" * 20_000)
    with pytest.raises(CaptureTooLargeError):
        check_content_size("x" * 20_001)


def test_error_messages_never_echo_the_value():
    secret = "javascript:steal('SECRET-VALUE')"
    with pytest.raises(InvalidOriginError) as exc:
        validate_url(secret)
    assert "SECRET-VALUE" not in str(exc.value)


# -- verified / search query ---------------------------------------------------


@pytest.mark.parametrize(
    ("source_type", "origin_app", "has_sources", "expected"),
    [
        ("manual", "", False, True),
        ("manual", "Google", False, True),
        ("mcp", "Claude", True, True),
        ("mcp", "Claude", False, False),
        ("extension", "Acme Blog", True, True),
        ("extension", "Acme Blog", False, False),
        ("extension", "Google", True, False),  # a query is a topic, even with a search URL
        ("extension", " google ", True, False),
    ],
)
def test_verified_matrix(source_type, origin_app, has_sources, expected):
    assert verified_for(source_type, origin_app, has_sources) is expected


def test_is_search_query_and_compute_verified_use_the_same_rule():
    query = CaptureOrigin(source_type="extension", origin_app="Google", sources=(SourceLink("https://g.com/s"),))
    assert is_search_query(query) and compute_verified(query) is False
    assert not is_search_query(CaptureOrigin(source_type="mcp", origin_app="Google"))


# -- claims ---------------------------------------------------------------------


def test_resolve_claims_detailed_reasons_and_trust():
    ok, nosrc, query, ghost = (uuid4() for _ in range(4))
    raw = [
        RawClaim(text="a 1", source_capture_id=str(ok)),
        RawClaim(text="b 2", source_capture_id=str(nosrc)),
        RawClaim(text="c 3", source_capture_id=str(query)),
        RawClaim(text="d 4", source_capture_id=str(ghost)),
        RawClaim(text="e 5", source_capture_id="nope"),
    ]
    retained, dropped = resolve_claims_detailed(
        raw, {ok, nosrc, query}, unverified_ids={nosrc, query}, query_ids={query}
    )
    assert [(c.text, c.verified) for c in retained] == [("a 1", True), ("b 2", False)]
    assert [d.claim.text for d in dropped] == ["c 3", "d 4", "e 5"]
    assert dropped[0].reason == SEARCH_QUERY_REASON
    assert dropped[1].reason.startswith(UNRESOLVED_SOURCE_REASON)


def test_resolve_claims_keeps_its_old_shape():
    cid = uuid4()
    retained, dropped = resolve_claims(
        [RawClaim(text="x", source_capture_id=str(cid)), RawClaim(text="y", source_capture_id="bad")],
        {cid},
    )
    assert [c.source_capture_id for c in retained] == [cid]
    assert [c.text for c in dropped] == ["y"]


# -- number coverage and unverified claims -----------------------------------------


def _claim(text, verified):
    return RetainedClaim(text=text, source_capture_id=uuid4(), verified=verified)


def test_unverified_claims_do_not_cover_numbers():
    check = NumberCoverageCheck()
    claims = [_claim("Due on 15", True), _claim("Rate is 40", False)]
    result = check.check("Due 15, rate 40, and 7.", claims, NETWORK)
    assert result.passed is False
    assert result.data["numbers"] == ["40", "7"]
    assert result.data["unverified_numbers"] == ["40"]
    assert "no source" in (result.reason or "")


def test_failed_check_data_is_unchanged_without_unverified_numbers():
    result = NumberCoverageCheck().check("Pay 999", [_claim("x", True)], NETWORK)
    assert result.data == {"numbers": ["999"]}
    assert "no source" not in (result.reason or "")


def test_a_verified_claim_covers_a_number_also_seen_in_an_unverified_one():
    claims = [_claim("rate 40", False), _claim("the rate is 40 percent", True)]
    assert NumberCoverageCheck().check("Rate 40", claims, NETWORK).passed


# -- idea guard -----------------------------------------------------------------


def test_invented_numbers_finds_only_numbers_missing_from_the_texts():
    idea = IdeaConcept(title="2025 deadlines", summary="Pay 15 by June 15.")
    assert invented_numbers(idea, ["Due June 15"]) == ["2025"]
    assert invented_numbers(idea, ["Due June 15", "Tax year 2025 guide"]) == []


def test_fallback_idea_uses_the_first_line_and_never_a_half_number():
    idea = fallback_idea("\n  Quarterly taxes 2026  \nsecond line 999")
    assert (idea.title, idea.summary) == ("Quarterly taxes 2026", "")
    assert fallback_idea("how to file 1099-NEC", search_query=True).title == "Research: how to file 1099-NEC"
    long_line = "x" * 70 + " 123456789012"
    title = fallback_idea(long_line).title
    assert len(title) <= 80 and "1234" not in title.replace("123456789012", "")
    assert fallback_idea("   \n  ").title == "Saved capture"


# -- time zone and the date ------------------------------------------------------------


def test_today_in_the_business_zone():
    assert today_in("America/Los_Angeles", NOW) == "Sunday, November 8, 2026"
    # 03:00 UTC on Nov 9 is still Nov 8 in Los Angeles, and already Nov 9 in UTC.
    late = dt.datetime(2026, 11, 9, 3, 0, tzinfo=dt.UTC)
    assert today_in("America/Los_Angeles", late) == "Sunday, November 8, 2026"
    assert today_in("UTC", late) == "Monday, November 9, 2026"
    assert today_in("Not/AZone", late) == "Sunday, November 8, 2026"  # falls back to the default


def test_profile_timezone_default_and_validation():
    assert ProfileFields(name="x").timezone == "America/Los_Angeles"
    assert ProfileFields(name="x", timezone="America/New_York").timezone == "America/New_York"
    with pytest.raises(ValidationError):
        ProfileFields(name="x", timezone="Mars/Olympus")
    with pytest.raises(ValueError):
        validate_timezone("nope")
