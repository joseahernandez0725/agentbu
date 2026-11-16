"""Tests for the professional-services style pack (Requirements 9.4, 10.3)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from jinja2 import UndefinedError

from contentbu.checks import LengthLimitCheck, NumberCoverageCheck, get_check
from contentbu.style import AdvisoryRule, StylePack

_PACK_FILE = Path(__file__).resolve().parents[3] / "apps" / "professional-services" / "style" / "pack.py"


def _load_pack():
    spec = importlib.util.spec_from_file_location("_ps_pack_under_test", _PACK_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_pack()


@pytest.fixture(scope="module")
def pack():
    return _load_pack()


# Variables each template requires (documented in each template's header comment).
_RULE = AdvisoryRule(slug="r", description="d", prompt_instruction="i")
_CAPTURE = {
    "id": "cap-1",
    "content": "text",
    "source_url": "https://irs.gov",
    "source_title": "IRS page",
    "origin_app": "Claude",
    "captured_at": "2026-11-10",
    "verified": True,
    "kind": "research",
}
REQUIRED_VARS = {
    "generation_prompt": {
        "business_name": "ContaBu",
        "description": "desc",
        "audience": ["bookkeepers"],
        "voice_samples": ["VOICE-SAMPLE"],
        "owner_edits": [{"original": "ORIG-TEXT", "edited": "EDITED-TEXT", "language": "en"}],
        "rejected_ideas": ["REJECTED-IDEA"],
        "idea_title": "Quarterly taxes",
        "idea_summary": "summary",
        "captures": [_CAPTURE],
        "network_name": "X",
        "max_length": 280,
        "hard_rules": ["HARD-RULE"],
        "today": "Sunday, November 8, 2026",
        "languages": ["en"],
        "required_lines": [],
        "owner_language": "en",
    },
    "idea_prompt": {
        "business_name": "ContaBu",
        "topics": ["taxes"],
        "audience": ["bookkeepers"],
        "captures": [_CAPTURE],
        "rejected_ideas": ["REJECTED-IDEA"],
        "today": "Sunday, November 8, 2026",
        "kind": "research",
        "avoid_numbers": [],
    },
    "classification_prompt": {"topics": ["taxes"], "audience": ["bookkeepers"], "content": "some content"},
    "review_prompt": {"post_text": "A post", "advisory_rules": [_RULE], "owner_language": "en"},
}


def test_slug_and_protocol(pack):
    assert pack.slug == "professional-services"
    assert pack.languages == ("en", "es")
    assert isinstance(pack, StylePack)


def test_networks_and_limits(pack):
    nets = pack.networks()
    assert set(nets) == {"x", "linkedin"}
    assert pack.network("x").max_length == 280
    assert pack.network("linkedin").max_length == 3000
    assert pack.network("x").display_name == "X"
    assert pack.network("linkedin").display_name == "LinkedIn"
    with pytest.raises(KeyError):
        pack.network("instagram")


def test_declares_check_slugs(pack):
    assert pack.check_slugs == ("length_limit", "number_coverage")


def test_checks_resolve_lazily_through_registry(pack):
    checks = pack.deterministic_checks
    assert [c.slug for c in checks] == ["length_limit", "number_coverage"]
    assert isinstance(checks[0], LengthLimitCheck)
    assert isinstance(checks[1], NumberCoverageCheck)
    assert isinstance(get_check("number_coverage"), NumberCoverageCheck)


def test_advisory_rules(pack):
    assert [r.slug for r in pack.advisory_rules] == ["no_personalized_tax_advice"]
    assert pack.advisory_rules[0].prompt_instruction


def test_hard_rules(pack):
    text = " ".join(pack.hard_rules).lower()
    assert "personalized tax advice" in text
    assert "every number cites its source" in text


@pytest.mark.parametrize("name", sorted(REQUIRED_VARS))
def test_templates_render_with_sample_context(pack, name):
    out = getattr(pack, name).render(**REQUIRED_VARS[name])
    assert out.strip()
    assert "{{" not in out


def test_generation_prompt_constraints(pack):
    out = pack.generation_prompt.render(**REQUIRED_VARS["generation_prompt"])
    assert "bullet points" in out
    assert "numbered lists" in out
    assert "Do not add any number" in out
    assert "source_capture_id" in out and '"texts"' in out and "post_text" not in out
    for marker in ("VOICE-SAMPLE", "ORIG-TEXT", "EDITED-TEXT", "REJECTED-IDEA", "HARD-RULE", "cap-1"):
        assert marker in out
    assert "280" in out


def test_classification_prompt_structured_output(pack):
    out = pack.classification_prompt.render(**REQUIRED_VARS["classification_prompt"])
    assert "business_relevant" in out and "personal" in out
    assert "taxes" in out and "bookkeepers" in out


def test_review_prompt_lists_rules(pack):
    out = pack.review_prompt.render(**REQUIRED_VARS["review_prompt"])
    assert "flags" in out and _RULE.slug in out


@pytest.mark.parametrize(
    ("name", "var"),
    [(n, v) for n, ctx in sorted(REQUIRED_VARS.items()) for v in sorted(ctx)],
)
def test_missing_variable_raises(pack, name, var):
    ctx = dict(REQUIRED_VARS[name])
    del ctx[var]
    with pytest.raises(UndefinedError):
        getattr(pack, name).render(**ctx)


def test_generation_prompt_marks_unverified_and_search_query_captures(pack):
    ctx = dict(REQUIRED_VARS["generation_prompt"])
    ctx["captures"] = [
        {**_CAPTURE, "id": "cap-nosrc", "verified": False},
        {**_CAPTURE, "id": "cap-query", "verified": False, "kind": "search_query"},
        {**_CAPTURE, "id": "cap-ok"},
    ]
    out = pack.generation_prompt.render(**ctx)
    assert "[capture cap-nosrc] [no source]" in out
    assert "[capture cap-query] [search query: a topic, not a source]" in out
    assert "[capture cap-ok] IRS page" in out and "[capture cap-ok] [" not in out
    assert "Today is Sunday, November 8, 2026" in out


def test_idea_prompt_date_query_and_avoid_numbers(pack):
    ctx = dict(REQUIRED_VARS["idea_prompt"])
    out = pack.idea_prompt.render(**ctx)
    assert "Today is Sunday, November 8, 2026" in out
    assert "only a search query" not in out and "previous attempt" not in out
    ctx.update(kind="search_query", avoid_numbers=["2025", "40"])
    out = pack.idea_prompt.render(**ctx)
    assert "only a search query" in out
    assert "2025, 40" in out
