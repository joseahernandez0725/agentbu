"""Two one-line additions for an app that drafts replies to public reviews: a reasoning default and a public module."""
from __future__ import annotations

import agentbu
from agentbu.config import DEFAULT_REASONING_BY_PURPOSE
from agentbu.testing.app_shape import import_problems
from agentbu.testing.nebius_support import make_settings


def test_a_review_reply_runs_without_reasoning():
    assert DEFAULT_REASONING_BY_PURPOSE["review_reply"] is False
    assert make_settings().reasoning_enabled("review_reply") is False


def test_the_privacy_module_is_public_and_an_app_may_import_it(tmp_path):
    assert "agentbu.privacy" in agentbu.PUBLIC_MODULES
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "m.py").write_text("from agentbu.privacy import clean, contains_private_item\n", encoding="utf-8")
    assert import_problems(package, agentbu.PUBLIC_MODULES) == []
