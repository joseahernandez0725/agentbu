"""Tests for the industry loader of the base (``agentbu.style.loader``). It needs no app."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

import agentbu.style.loader as loader
from agentbu.style import UnknownStylePackError, clear_industry_cache, load_industry_definition

FAKE_INDUSTRY = '''
class Industry:
    slug = {slug!r}
    languages = ("en", "es")
def build_industry():
    return Industry()
'''


def _fake(root: Path, folder: str, slug: str | None = None) -> None:
    d = root / folder
    d.mkdir(parents=True)
    (d / "industry.py").write_text(FAKE_INDUSTRY.format(slug=slug or folder), encoding="utf-8")


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    clear_industry_cache()
    monkeypatch.setattr(loader, "_warned_legacy", False)
    for name in ("AGENTBU_INDUSTRIES_DIR", "CONTENTBU_APPS_DIR"):
        monkeypatch.delenv(name, raising=False)
    yield
    clear_industry_cache()


def test_loads_the_shipped_industries():
    assert load_industry_definition("professional-services").languages == ("en", "es")
    assert load_industry_definition("construction").languages == ("en", "es")


def test_unknown_slug_names_the_slug(tmp_path):
    with pytest.raises(UnknownStylePackError, match="nope") as exc:
        load_industry_definition("nope", tmp_path)
    assert exc.value.slug == "nope"


def test_folder_without_build_industry_is_rejected(tmp_path):
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "industry.py").write_text("X = 1\n", encoding="utf-8")
    with pytest.raises(UnknownStylePackError, match="broken.*build_industry"):
        load_industry_definition("broken", tmp_path)


def test_slug_mismatch_is_rejected(tmp_path):
    _fake(tmp_path, "folder", slug="other")
    with pytest.raises(UnknownStylePackError, match="other.*folder"):
        load_industry_definition("folder", tmp_path)


@pytest.mark.parametrize("slug", ["..", ".", "", "../x", "a/b", "a\\b", "/etc"])
def test_traversal_slug_is_rejected(tmp_path, slug):
    _fake(tmp_path, "alpha")
    with pytest.raises(UnknownStylePackError):
        load_industry_definition(slug, tmp_path)


def test_two_industries_coexist_and_are_cached(tmp_path):
    _fake(tmp_path, "alpha")
    _fake(tmp_path, "beta")
    a = load_industry_definition("alpha", tmp_path)
    assert load_industry_definition("beta", tmp_path).slug == "beta"
    assert load_industry_definition("alpha", tmp_path) is a


def test_dir_from_the_new_variable(tmp_path, monkeypatch):
    _fake(tmp_path, "envind")
    monkeypatch.setenv("AGENTBU_INDUSTRIES_DIR", str(tmp_path))
    assert load_industry_definition("envind").slug == "envind"


def test_legacy_variable_still_works_and_warns_once_without_the_value(tmp_path, monkeypatch, caplog):
    _fake(tmp_path, "legacy")
    monkeypatch.setenv("CONTENTBU_APPS_DIR", str(tmp_path))
    with caplog.at_level(logging.WARNING, logger="agentbu.style"):
        assert load_industry_definition("legacy").slug == "legacy"
        loader.resolve_industries_dir()
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "AGENTBU_INDUSTRIES_DIR" in warnings[0].getMessage()
    assert str(tmp_path) not in warnings[0].getMessage()


def test_the_new_variable_wins_over_the_legacy_one(tmp_path, monkeypatch):
    _fake(tmp_path, "winner")
    monkeypatch.setenv("AGENTBU_INDUSTRIES_DIR", str(tmp_path))
    monkeypatch.setenv("CONTENTBU_APPS_DIR", str(tmp_path / "elsewhere"))
    assert loader.resolve_industries_dir() == tmp_path
