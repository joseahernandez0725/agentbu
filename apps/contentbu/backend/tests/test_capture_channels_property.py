"""Property tests C1 and C4 of the capture spec (fakes only, real test Postgres).

C1 - Channel-independent privacy boundary (extends skeleton-core Property 1).
C4 - Origin round trip and URL safety (extends Property 7).
"""

from __future__ import annotations

import datetime as dt

import pytest
from capture_support import temp_business
from hypothesis import given, settings
from hypothesis import strategies as st

from contentbu.components import Classification, FakeClassifier, FakeIdeaGenerator
from agentbu.origin import (
    CaptureOrigin,
    InvalidOriginError,
    OverrideNotAllowedError,
    SourceLink,
    normalize_origin,
    validate_url,
)
from agentbu.schemas import CaptureOut
from contentbu.schemas import ClaimOut, ClaimSourceOut
from contentbu.services import CaptureDeps, submit_capture

pytestmark = pytest.mark.integration

NOW = dt.datetime(2026, 11, 8, 12, 0, tzinfo=dt.UTC)

_safe_chars = st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00<")
_text = st.text(alphabet=_safe_chars, max_size=25)
_hosts = st.from_regex(r"[a-z][a-z0-9-]{0,15}(\.[a-z]{2,6}){1,2}", fullmatch=True)
_paths = st.from_regex(r"(/[A-Za-z0-9._~-]{0,12}){0,4}", fullmatch=True)
valid_urls = st.builds(
    lambda scheme, host, path: f"{scheme}://{host}{path}",
    st.sampled_from(["http", "https"]),
    _hosts,
    _paths,
)
hostile_urls = st.one_of(
    st.sampled_from(
        [
            "javascript:alert(1)",
            "JaVaScRiPt:alert(1)",
            "data:text/html,<b>x</b>",
            "file:///etc/passwd",
            "ftp://a.com/x",
            "//a.com/x",
            "a.com/x",
            "https://",
            "https://user:pw@a.com/",
            "https://a .com/",
            "vbscript:x",
        ]
    ),
    st.builds(lambda host, path: f"https://u:p@{host}{path}", _hosts, _paths),
    st.text(max_size=40),
)
links = st.builds(SourceLink, valid_urls, _text.filter(lambda t: len(t) <= 300))

SOURCE_TYPES = ["manual", "mcp", "extension"]


# --------------------------------------------------------------------------------
# C1
# --------------------------------------------------------------------------------

_op = st.tuples(
    st.integers(0, 3),  # which base content
    st.sampled_from([Classification.BUSINESS_RELEVANT, Classification.PERSONAL]),
    st.booleans(),  # owner_override
    st.sampled_from(SOURCE_TYPES),
    st.booleans(),  # carries a source link
)


# Feature: capture, Property C1: Channel-independent privacy boundary
# Validates: Requirements 4.2, 4.3, 4.5, 10.1
@settings(max_examples=100, deadline=None)
@given(ops=st.lists(_op, min_size=1, max_size=10))
async def test_c1_privacy_boundary_holds_for_every_channel(session_factory, ops):
    async with temp_business(session_factory) as (repo, _, bid):
        # ---- independent oracle ----
        reaches_classifier = [
            (cls, source_type)
            for _, cls, override, source_type, _ in ops
            if not override  # an override skips the classifier (and is refused off manual)
        ]
        expected_stored = []
        refused = 0
        for k, (base, cls, override, source_type, has_link) in enumerate(ops):
            if override and source_type != "manual":
                refused += 1
            elif override or cls is Classification.BUSINESS_RELEVANT:
                expected_stored.append((f"<{k}:{base}> note", source_type))
        expected_discards = sum(1 for cls, _ in reaches_classifier if cls is Classification.PERSONAL)

        classifier = FakeClassifier([cls for cls, _ in reaches_classifier])
        deps = CaptureDeps(repo, classifier, FakeIdeaGenerator())

        refused_seen = 0
        for k, (base, cls, override, source_type, has_link) in enumerate(ops):
            content = f"<{k}:{base}> note"
            url = f"https://example.com/u{k}/"
            title = f"Title-{k}-xyz"
            origin = CaptureOrigin(
                source_type=source_type,
                origin_app="Claude" if source_type == "mcp" else "",
                sources=(SourceLink(url, title),) if has_link else (),
            )
            if override and source_type != "manual":
                with pytest.raises(OverrideNotAllowedError):
                    await submit_capture(deps, bid, content, True, origin, now=NOW)
                refused_seen += 1
                continue
            out = await submit_capture(deps, bid, content, override, origin, now=NOW)
            if out.discarded_count is not None:
                dumped = out.model_dump_json()
                assert content not in dumped and url not in dumped and title not in dumped
                assert out.override_available is (source_type == "manual")

        stored = [(c.content, c.source_type) for c in await repo.list_captures(bid)]
        assert stored == expected_stored
        assert refused_seen == refused
        assert await repo.get_discarded_count(bid) == expected_discards
        # Nothing about a discarded capture is stored anywhere in captures.
        everything = " ".join(
            f"{c.content} {c.source_url} {c.source_title}" for c in await repo.list_captures(bid)
        )
        for k, (_, cls, override, _, _) in enumerate(ops):
            if cls is Classification.PERSONAL and not override:
                assert f"example.com/u{k}/" not in everything
                assert f"Title-{k}-xyz" not in everything
        # Refused overrides never reached the classifier.
        assert len(classifier.contents) == len(reaches_classifier)


# --------------------------------------------------------------------------------
# C4
# --------------------------------------------------------------------------------


# Feature: capture, Property C4: Origin round trip and URL safety
# Validates: Requirements 1.1 to 1.9, 10.3
@settings(max_examples=200, deadline=None)
@given(url=hostile_urls)
def test_c4_unsafe_urls_are_never_accepted(url):
    try:
        out = validate_url(url)
    except InvalidOriginError:
        return
    # Accepted: unchanged, and a plain http(s) URL.
    assert out == url
    assert url.lower().startswith(("http://", "https://"))
    assert "@" not in url.split("/", 3)[2]


# Feature: capture, Property C4: Origin round trip and URL safety
@settings(max_examples=200, deadline=None)
@given(
    source_type=st.sampled_from(SOURCE_TYPES),
    app=_text.filter(lambda t: len(t) <= 100),
    sources=st.lists(links, max_size=10),
    lone_url=st.one_of(st.just(""), valid_urls),
    lone_title=_text.filter(lambda t: len(t) <= 300),
    delta=st.integers(-10_000_000, 10_000_000),
)
def test_c4_normalize_invariants(source_type, app, sources, lone_url, lone_title, delta):
    given_time = NOW + dt.timedelta(seconds=delta)
    origin = CaptureOrigin(
        source_type=source_type,
        source_url=lone_url,
        source_title=lone_title,
        origin_app=app,
        captured_at=given_time,
        sources=tuple(sources),
    )
    out = normalize_origin(origin, NOW)
    assert out.origin_app == app
    assert out.captured_at == min(given_time, NOW)
    if sources:
        assert out.sources == tuple(sources)
        assert (out.source_url, out.source_title) == (sources[0].url, sources[0].title)
    elif lone_url:
        assert out.sources == (SourceLink(lone_url, lone_title),)
        assert (out.source_url, out.source_title) == (lone_url, lone_title)
    else:
        assert out.sources == () and out.source_url == ""
    if out.sources:
        assert out.sources[0].url == out.source_url


# Feature: capture, Property C4: Origin round trip and URL safety
@settings(max_examples=100, deadline=None)
@given(
    source_type=st.sampled_from(SOURCE_TYPES),
    app=_text.filter(lambda t: len(t) <= 100),
    sources=st.lists(links, max_size=5),
    omitted=st.booleans(),
    delta=st.integers(-10_000_000, 10_000_000),
)
async def test_c4_stored_origin_reads_back_unchanged(
    session_factory, source_type, app, sources, omitted, delta
):
    async with temp_business(session_factory) as (repo, _, bid):
        origin = (
            CaptureOrigin(source_type=source_type)
            if omitted
            else CaptureOrigin(
                source_type=source_type,
                origin_app=app,
                captured_at=NOW + dt.timedelta(seconds=delta),
                sources=tuple(sources),
            )
        )
        deps = CaptureDeps(
            repo, FakeClassifier(default=Classification.BUSINESS_RELEVANT), FakeIdeaGenerator()
        )
        await submit_capture(deps, bid, "some research", False, origin, now=NOW)
        (row,) = await repo.list_captures(bid)
        out = CaptureOut.model_validate(row)

        expected = normalize_origin(origin, NOW)
        assert out.source_type == source_type
        assert out.source_url == expected.source_url
        assert out.source_title == expected.source_title
        assert out.origin_app == expected.origin_app
        assert out.captured_at == expected.captured_at
        assert [(s.url, s.title) for s in out.sources] == [(s.url, s.title) for s in expected.sources]
        if omitted:
            assert (out.source_url, out.source_title, out.origin_app, out.sources) == ("", "", "", [])
        assert out.source_url == "" or out.source_url.startswith(("http://", "https://"))
        # JSON round trip (extends skeleton-core Property 7).
        assert CaptureOut.model_validate_json(out.model_dump_json()) == out
        claim = ClaimOut(
            id=out.id,
            text="c",
            source_capture_id=out.id,
            source=ClaimSourceOut.model_validate(row),
        )
        assert ClaimOut.model_validate_json(claim.model_dump_json()) == claim


async def test_c4_hostile_url_is_never_stored_and_costs_nothing(session_factory):
    async with temp_business(session_factory) as (repo, _, bid):
        classifier = FakeClassifier(default=Classification.BUSINESS_RELEVANT)
        deps = CaptureDeps(repo, classifier, FakeIdeaGenerator())
        for bad in ("javascript:alert(1)", "file:///etc/passwd", "https://u:p@a.com/"):
            with pytest.raises(InvalidOriginError):
                await submit_capture(
                    deps, bid, "x", False,
                    CaptureOrigin(source_type="mcp", sources=(SourceLink(bad),)), now=NOW,
                )
        assert await repo.list_captures(bid) == []
        assert classifier.contents == []  # refused before any Nebius call
