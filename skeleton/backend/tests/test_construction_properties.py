"""Properties K2, K3, K4, K7 and K9 of the construction spec (pure parts; the database parts are in
``test_construction_post_flow.py``).

Business data is fictional (``Test Contractor``, license ``0000000``). Nebius is never called.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from number_oracle import oracle_numbers, oracle_uncovered, oracle_written

from contentbu.captions import compose_caption
from contentbu.checks import LengthLimitCheck, NumberCoverageCheck, RequiredLinesCheck
from contentbu.config import BACKEND_DIR
from contentbu.schemas import RawClaim, RetainedClaim
from contentbu.seed import SeedError, read_seed_file
from contentbu.services.claims import resolve_claims_detailed
from contentbu.services.postcheck import run_post_checks
from contentbu.style import load_style_pack
from contentbu.style.types import CheckContext, Network

PACK = load_style_pack("construction")
LANGS = ("en", "es")
REPO_APPS = BACKEND_DIR.parent.parent / "apps"

_LETTERS = st.text(alphabet="abcdefghij klmnop.,!\n", min_size=0, max_size=60)
# A post body that is not blank: a blank text is its own failure (non_empty_text), tested in test_blank_text.py.
_BODY = _LETTERS.filter(lambda text: text.strip())
_DIGITS = st.text(alphabet="0123456789", min_size=1, max_size=8)
_NETWORK = st.sampled_from(list(PACK.networks().values()))

# Rule data: valid, or one of the invalid shapes (missing, malformed, other state).
_VALID_RULE_DATA = st.builds(
    lambda number: {"license_number": number, "license_state": "CA"}, _DIGITS
)
_INVALID_RULE_DATA = st.one_of(
    st.just({}),
    st.builds(lambda n: {"license_number": n}, _DIGITS),
    st.builds(lambda n: {"license_number": n, "license_state": "NY"}, _DIGITS),
    st.builds(lambda n: {"license_number": "x" + n, "license_state": "CA"}, _DIGITS),
    st.just({"license_number": "123456789", "license_state": "CA"}),
    st.just({"license_number": "0000000", "license_state": ""}),
)


def _line(rule_data: dict[str, str]) -> str | None:
    """Independent statement of the rule: the California line, or None when the data cannot make one."""
    number, state = rule_data.get("license_number", ""), rule_data.get("license_state", "")
    if state == "CA" and number.isascii() and number.isdigit() and 1 <= len(number) <= 8:
        return f"CSLB Lic. #{number}"
    return None


def _failed_slugs(report) -> list[str]:
    return [f.check_slug for f in report.failures]


# Feature: construction, Property K2: License line
# **Validates: Requirements 8.2, 8.3, 8.4, 8.5, 11.2**
@settings(max_examples=300)
@given(
    rule_data=st.one_of(_VALID_RULE_DATA, _INVALID_RULE_DATA),
    bodies=st.fixed_dictionaries({lang: _BODY for lang in LANGS}),
    include=st.fixed_dictionaries({lang: st.sampled_from(["exact", "absent", "lowercase"]) for lang in LANGS}),
    network=_NETWORK,
    # The owner's choice: not set (the default, on), explicitly on, or off.
    setting=st.sampled_from([None, "on", "off"]),
)
def test_k2_post_is_compliant_only_with_the_exact_line_in_every_language(
    rule_data, bodies, include, network, setting
):
    rule_data = {**rule_data, **({"license_line": setting} if setting else {})}
    if setting == "off":
        # Nothing is required, so whatever the rule data holds, no line is asked for and none is checked.
        texts = {lang: bodies[lang] for lang in LANGS}
        report = run_post_checks(PACK, rule_data, texts, [], network)
        assert report.compliant, report.failures
        assert "required_lines" not in _failed_slugs(report)
        return
    line = _line(rule_data)
    texts = {}
    for lang in LANGS:
        shown = line or "CSLB Lic. #0000000"
        tail = {"exact": shown, "absent": "", "lowercase": shown.lower()}[include[lang]]
        texts[lang] = f"{bodies[lang]}\n{tail}"
    report = run_post_checks(PACK, rule_data, texts, [], network)
    every_language_has_the_line = line is not None and all(line in texts[lang] for lang in LANGS)
    assert report.compliant == every_language_has_the_line
    if not report.compliant:
        assert "required_lines" in _failed_slugs(report)
        failure = next(f for f in report.failures if f.check_slug == "required_lines")
        if line is None:
            assert failure.data["rule_data_error"] in {"license_number", "license_state"}
        else:
            missing = {(m["language"], m["line"]) for m in failure.data["missing"]}
            assert missing == {(lang, line) for lang in LANGS if line not in texts[lang]}


def test_k2_a_single_language_pack_with_no_lines_is_unaffected():
    check = RequiredLinesCheck()
    ctx = CheckContext({"en": "Hello."}, ("en",), ())
    assert check.check("Hello.", [], Network("n", 100, "N"), ctx).passed
    assert check.check("Hello.", [], Network("n", 100, "N")).passed  # no context at all


# Feature: construction, Property K3: Caption length
# **Validates: Requirements 6.4, 6.5, 6.6, 11.3**
@settings(max_examples=300)
@given(
    texts=st.fixed_dictionaries({lang: _LETTERS for lang in LANGS}),
    max_length=st.integers(1, 150),
)
def test_k3_compliant_only_if_the_caption_fits(texts, max_length):
    network = Network("n", max_length, "Net")
    caption = compose_caption(texts, LANGS)
    ctx = CheckContext(texts, LANGS, ())
    result = LengthLimitCheck().check(caption, [], network, ctx)
    assert result.passed == (len(caption) <= max_length)
    if not result.passed:
        assert result.data["parts"] == {lang: len(texts[lang]) for lang in LANGS}
        assert result.data["length"] == len(caption) == sum(len(t) for t in texts.values()) + 2
        assert result.data["max_length"] == max_length


@settings(max_examples=100)
@given(text=_LETTERS, max_length=st.integers(1, 80))
def test_k3_a_single_language_post_gives_the_old_result(text, max_length):
    network = Network("n", max_length, "Net")
    old = LengthLimitCheck().check(text, [], network)
    new = LengthLimitCheck().check(compose_caption({"en": text}, ("en",)), [], network, CheckContext({"en": text}, ("en",), ()))
    assert compose_caption({"en": text}, ("en",)) == text
    assert (new.passed, new.reason, new.data) == (old.passed, old.reason, old.data)


def test_k3_the_real_networks_have_the_published_limits():
    assert {n.slug: n.max_length for n in PACK.networks().values()} == {"instagram": 2200, "facebook": 63206}


# Feature: construction, Property K4: Numbers in both languages
# **Validates: Requirements 8.5, 8.6, 11.4**
_WRITTEN = st.sampled_from(
    ["5", "05", "15%", "2.5", "$1,000", "1,200", "1.200", "12", "300", "$40", "7", "2026"]
)


@st.composite
def _text_with_numbers(draw):
    parts = []
    for _ in range(draw(st.integers(0, 5))):
        parts.append(draw(st.sampled_from(["pay ", "about ", "cost ", "tile ", "y ", "\n"])))
        parts.append(draw(_WRITTEN))
        parts.append(draw(st.sampled_from([" ", ". ", ", ", "!"])))
    return "".join(parts)


@settings(max_examples=300)
@given(
    en=_text_with_numbers(),
    es=_text_with_numbers(),
    claim_specs=st.lists(st.tuples(_text_with_numbers(), st.booleans()), max_size=4),
    number=_DIGITS,
)
def test_k4_every_written_number_is_covered_or_the_post_is_not_compliant(en, es, claim_specs, number):
    line = f"CSLB Lic. #{number}"
    texts = {"en": f"{en}\n{line}", "es": f"{es}\n{line}"}
    claims = [RetainedClaim(text=t, source_capture_id=uuid4(), verified=v) for t, v in claim_specs]
    rule_data = {"license_number": number, "license_state": "CA"}
    network = PACK.network("facebook")  # the length cannot be what fails
    report = run_post_checks(PACK, rule_data, texts, claims, network)
    caption = compose_caption(texts, LANGS)
    outside_the_line = caption.replace(line, " ")
    covered_texts = [t for t, v in claim_specs if v]
    expected = oracle_uncovered(outside_the_line, covered_texts)
    coverage_failed = "number_coverage" in _failed_slugs(report)
    assert coverage_failed == bool(expected)
    if coverage_failed:
        reported = next(f for f in report.failures if f.check_slug == "number_coverage").data["numbers"]
        assert set(reported) == expected
        assert all(n in caption for n in reported)  # reported verbatim, as written
        assert reported == [n for n in oracle_written(outside_the_line) if n in expected]
    # The license line itself never fails the number check, whatever its digits are.
    assert report.compliant == (not expected)


@settings(max_examples=100)
@given(number=_DIGITS)
def test_k4_the_license_line_digits_never_fail_the_number_check(number):
    line = f"CSLB Lic. #{number}"
    ctx = CheckContext({"en": line}, ("en",), (line,))
    assert NumberCoverageCheck().check(line, [], PACK.network("instagram"), ctx).passed


def test_k4_thousands_separators_of_either_language_match():
    claims = [RetainedClaim(text="The rebate is 1,200 dollars.", source_capture_id=uuid4())]
    texts = {"en": "Rebate: $1,200.", "es": "Reembolso: $1.200."}
    check = NumberCoverageCheck().check(compose_caption(texts, LANGS), claims, PACK.network("instagram"))
    assert check.passed
    assert oracle_numbers("$1.200") == ["1", "200"]


@settings(max_examples=100)
@given(n_valid=st.integers(0, 4), n_foreign=st.integers(0, 4))
def test_k4_a_claim_citing_another_business_capture_is_dropped(n_valid, n_foreign):
    mine = {uuid4() for _ in range(n_valid)}
    raw = [RawClaim(text="claim 1", source_capture_id=str(c)) for c in mine]
    raw += [RawClaim(text="claim 2", source_capture_id=str(uuid4())) for _ in range(n_foreign)]
    retained, dropped = resolve_claims_detailed(raw, mine)
    assert {c.source_capture_id for c in retained} <= mine
    assert len(dropped) == n_foreign
    assert all(d.code == "unresolved_source" for d in dropped)


# Feature: construction, Property K7: TODO markers
# **Validates: Requirements 2.2, 2.4, 2.5, 2.6, 11.7**
@pytest.fixture(scope="module")
def seed_apps(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("k7-apps")
    shutil.copytree(
        REPO_APPS / "construction" / "style",
        root / "construction" / "style",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (root / "construction" / "businesses" / "test-contractor").mkdir(parents=True)
    return root


_TODO = st.sampled_from(["TODO(owner)", "TODO(owner): fill this in", "x TODO(owner) y"])
_CLEAN = st.text(alphabet="abcdefghij XYZ.,-_", min_size=1, max_size=30)
_PLACE = st.sampled_from(
    [
        ("profile", "name"),
        ("profile", "description"),
        ("profile", "audience", 0),
        ("profile", "topics", 1),
        ("profile", "trusted_sources", 0),
        ("profile", "voice_samples", 0),
        ("profile", "hard_rules", 1),
        ("profile", "rule_data", "license_number"),
        ("profile", "rule_data", "license_state"),
    ]
)


def _doc(clean) -> dict:
    return {
        "style_pack": "construction",
        "profile": {
            "name": clean(),
            "description": clean(),
            "audience": [clean(), clean()],
            "topics": [clean(), clean()],
            "trusted_sources": [clean()],
            "voice_samples": [clean()],
            "hard_rules": [clean(), clean()],
            "owner_language": "es",
            "rule_data": {"license_number": "0000000", "license_state": "CA"},
        },
    }


def _set(doc: dict, place: tuple, value: str) -> None:
    node = doc
    for key in place[:-1]:
        node = node[key]
    node[place[-1]] = value


def _path(place: tuple) -> str:
    return "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in place).lstrip(".")


@settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(place=_PLACE, marker=_TODO, clean=_CLEAN)
def test_k7_a_todo_marker_anywhere_fails_with_the_path_and_no_value(seed_apps, place, marker, clean):
    doc = _doc(lambda: clean)
    _set(doc, place, marker)
    path = seed_apps / "construction" / "businesses" / "test-contractor" / "profile.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(SeedError) as info:
        read_seed_file("construction", "test-contractor", seed_apps)
    assert _path(place) in str(info.value)
    assert "TODO(owner)" not in str(info.value)  # paths only, never the placeholder text


@settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(clean=_CLEAN, number=_DIGITS)
def test_k7_a_profile_with_valid_rule_data_and_no_marker_loads(seed_apps, clean, number):
    doc = _doc(lambda: clean)
    doc["profile"]["rule_data"]["license_number"] = number
    path = seed_apps / "construction" / "businesses" / "test-contractor" / "profile.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    seed = read_seed_file("construction", "test-contractor", seed_apps)
    assert seed.profile.rule_data["license_number"] == number


async def test_k7_a_refused_profile_writes_nothing(seed_apps):
    """The seed validates every file before any database work: a session that is never touched proves it."""
    from contentbu.seed import load_industry

    class _NoSession:
        def __getattr__(self, name):  # any use of the session fails the test
            raise AssertionError(f"database touched: {name}")

    doc = _doc(lambda: "clean")
    doc["profile"]["voice_samples"] = ["TODO(owner): paste your posts"]
    path = seed_apps / "construction" / "businesses" / "test-contractor" / "profile.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(SeedError):
        await load_industry(_NoSession(), "construction", "test-contractor", seed_apps)  # type: ignore[arg-type]


# Feature: construction, Property K9: Agnostic skeleton
# **Validates: Requirements 9.5, 9.6, 11.9**
# The plain English word "construction" is allowed ("bound at construction"); the industry's name as an
# identifier, a path or a spec reference is not.
_FORBIDDEN = re.compile(
    r"""["']construction["']|apps/construction|construction (?:spec|app|industry|pack)|"""
    r"""\bCSLB\b|\bInstagram\b|\bFacebook\b|\bcontractor\b|Master of the Fixes""",
    re.IGNORECASE,
)
_SKIP_DIRS = {"node_modules", ".venv", ".hypothesis", "__pycache__", "dist", ".pytest_cache", ".local", "tests"}
_SCANNED = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".html", ".css", ".ini", ".toml", ".mako"}


def _skeleton_files():
    skeleton = BACKEND_DIR.parent
    for path in skeleton.rglob("*"):
        if not path.is_file() or path.suffix not in _SCANNED:
            continue
        rel = path.relative_to(skeleton)
        if _SKIP_DIRS & set(rel.parts) or path.name.endswith((".test.ts", ".test.tsx")) or path.name == "package-lock.json":
            continue
        yield rel, path


def test_k9_the_skeleton_names_no_industry():
    hits = []
    for rel, path in _skeleton_files():
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if _FORBIDDEN.search(line):
                hits.append(f"{rel}:{number}: {line.strip()[:80]}")
    assert not hits, "industry words in the skeleton:\n" + "\n".join(hits)


def test_k9_the_scan_does_find_a_forbidden_word():
    assert _FORBIDDEN.search('pack = "construction"') and _FORBIDDEN.search("a Contractor")
    assert not _FORBIDDEN.search("bound at construction")


def test_k9_the_scan_covers_real_files():
    names = {rel.name for rel, _ in _skeleton_files()}
    assert {"schemas.py", "number_coverage.py", "App.tsx"} <= names


def test_k9_professional_services_keeps_its_text_only_defaults():
    from contentbu.style.capabilities import (
        pack_capture_inputs,
        pack_languages,
        pack_required_lines,
        pack_rule_data_fields,
    )

    pack = load_style_pack("professional-services")
    assert (pack_languages(pack), pack_capture_inputs(pack), pack_rule_data_fields(pack)) == (("en", "es"), ("text",), ())
    assert pack_required_lines(pack, {}) == ()
    report = run_post_checks(pack, {}, {"en": "A short post."}, [], pack.network("linkedin"))
    assert report.compliant
