"""Strings, events, limits and the review helpers (Requirements 4, 7, 11, 12, 13), with no model and no database."""
from __future__ import annotations

import ast
from pathlib import Path
from uuid import uuid4

import pytest

from reviewbu.events import EVENTS, log_event
from reviewbu.limits import ReviewBuLimits
from reviewbu.review import clean_review, first_name_of, name_words, summary_of
from reviewbu.strings import LANGUAGES, STRINGS, rule_text, text

PACKAGE = Path(__file__).resolve().parents[1] / "reviewbu"
RULE_PREFIXES = ("empty", "too_long", "offer", "promise", "price", "private", "reviewer_detail", "name", "number",
                 "language_unsupported", "language_mismatch", "slot", "claim", "review_failed", "review_unavailable")


def test_both_languages_have_the_same_keys_and_no_empty_value():
    assert set(STRINGS["en"]) == set(STRINGS["es"])
    assert all(v.strip() for lang in LANGUAGES for v in STRINGS[lang].values())


def test_every_rule_prefix_has_a_sentence_in_both_languages_and_the_limit_message_fills_in():
    for lang in LANGUAGES:
        for prefix in RULE_PREFIXES:
            assert rule_text(lang, prefix + ":some_rule")
        assert "7" in text(lang, "limit", limit=10, minutes=7)
    assert text("fr", "conflict") == STRINGS["en"]["conflict"]


def test_the_spanish_strings_use_tu_and_never_usted():
    spanish = " ".join(STRINGS["es"].values()).lower()
    assert "usted" not in spanish


def test_limits_default_to_the_specs_values():
    limits = ReviewBuLimits()
    assert (limits.drafts_per_hour, limits.open_max, limits.review_max_chars, limits.reply_max_chars) == (10, 50, 1500, 900)
    assert (limits.demo_retention_hours, limits.real_retention_days) == (24, 30)


def test_the_review_is_cleaned_of_private_items():
    cleaned = clean_review("Call me at (408) 555-0142 or ana@example.com, card 4111 1111 1111 1111. Great work!")
    assert "555" not in cleaned and "@" not in cleaned and "4111" not in cleaned
    assert "Great work!" in cleaned


@pytest.mark.parametrize("name,first", [
    ("Maria Lopez", "Maria"), ("  josé  ", "josé"), ("Ana-Maria R.", "Ana-Maria"), ("M", None), ("", None), (None, None),
    ("1234 Bob", None), ("x" * 31, None), ("O'Neil Pat", "O'Neil"),
])
def test_first_name_is_the_first_word_when_it_is_2_to_30_letters(name, first):
    assert first_name_of(name) == first


def test_name_words_are_letters_only_in_order():
    assert name_words("Maria G. Lopez-Duarte") == ["Maria", "G", "Lopez-Duarte"]


def test_the_summary_is_short_and_starts_with_the_stars():
    line = summary_of("a" * 500, 4)
    assert line.startswith("4 stars: ") and len(line) <= 120
    assert summary_of("Nice", None) == "Nice"


def test_an_event_refuses_anything_but_ids_counts_and_rule_names():
    with pytest.raises(ValueError):
        log_event("a reviewer said hello", uuid4())
    with pytest.raises(ValueError):
        log_event("reply_refused", "not-a-uuid")  # type: ignore[arg-type]
    assert "reply_refused" in EVENTS
    log_event("reply_refused", uuid4(), rules=("price:currency_sign", "free text with spaces"))


def _modules():
    return [p for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts]


def test_only_the_events_module_logs_and_nothing_prints():
    for path in _modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "print":
                pytest.fail(f"{path.name} prints")
            if path.name != "events.py":
                if isinstance(node, ast.Import) and any(a.name == "logging" for a in node.names):
                    pytest.fail(f"{path.name} imports logging")
                if isinstance(node, ast.ImportFrom) and node.module == "logging":
                    pytest.fail(f"{path.name} imports from logging")


def test_the_events_module_has_one_log_call_with_a_constant_message():
    tree = ast.parse((PACKAGE / "events.py").read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr in ("debug", "info", "warning", "error", "exception", "critical", "log")]
    assert len(calls) == 1
    assert isinstance(calls[0].args[0], ast.Constant) and "%s" in calls[0].args[0].value
