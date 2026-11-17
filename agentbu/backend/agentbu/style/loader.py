"""Industry loader.

A business row carries an industry slug in ``businesses.style_pack``. The slug ``<industry>`` resolves to
``<industries dir>/<industry>/industry.py``, which must expose ``build_industry() -> Industry``. Files are imported by
path, so the loader knows no industry by name: a new industry only adds a folder. An app loads its own half of the
industry (for example its prompts and pack) with :func:`import_module_from_path`.

The industries dir is, first match wins: the argument, ``AGENTBU_INDUSTRIES_DIR``, the legacy ``CONTENTBU_APPS_DIR``
(a warning is logged once per process; the value is never printed), then ``agentbu/industries`` of the repository.
Several industries coexist in one deployment. Industries are cached per (industries dir, slug); there is no global
"active" industry and no environment variable that selects one.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import sys
from pathlib import Path
from typing import Any

from agentbu.style.types import Industry

INDUSTRIES_DIR_ENV = "AGENTBU_INDUSTRIES_DIR"
LEGACY_APPS_DIR_ENV = "CONTENTBU_APPS_DIR"
# agentbu/backend/agentbu/style/loader.py -> style -> agentbu (package) -> backend -> agentbu -> industries
DEFAULT_INDUSTRIES_DIR = Path(__file__).resolve().parents[3] / "industries"
INDUSTRY_FILENAME = "industry.py"
BUILD_FUNCTION = "build_industry"

_log = logging.getLogger("agentbu.style")
_warned_legacy = False
_CACHE: dict[tuple[Path, str], Industry] = {}


class UnknownStylePackError(LookupError):
    """The slug does not resolve to a usable industry or style pack."""

    def __init__(self, slug: str, reason: str) -> None:
        super().__init__(f"unknown style pack {slug!r}: {reason}")
        self.slug = slug


def resolve_industries_dir(industries_dir: Path | str | None = None) -> Path:
    """The industries folder (see the module docstring for the order)."""
    global _warned_legacy
    if industries_dir is not None:
        return Path(industries_dir)
    env = os.environ.get(INDUSTRIES_DIR_ENV)
    if env:
        return Path(env)
    legacy = os.environ.get(LEGACY_APPS_DIR_ENV)
    if legacy:
        if not _warned_legacy:
            _warned_legacy = True
            _log.warning("%s is deprecated; set %s instead", LEGACY_APPS_DIR_ENV, INDUSTRIES_DIR_ENV)
        return Path(legacy)
    return DEFAULT_INDUSTRIES_DIR


def check_slug(slug: str) -> None:
    if (
        not isinstance(slug, str)
        or not slug
        or slug in {".", ".."}
        or "/" in slug
        or "\\" in slug
        or "\x00" in slug
    ):
        raise UnknownStylePackError(str(slug), "invalid slug")


def import_module_from_path(prefix: str, slug: str, path: Path) -> Any:
    """Import ``path`` under a unique module name, so files never collide in ``sys.modules``."""
    name = f"_{prefix}_{abs(hash(path))}_{slug.replace('-', '_')}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise UnknownStylePackError(slug, f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def load_industry_definition(
    slug: str, industries_dir: Path | str | None = None, *, use_cache: bool = True
) -> Industry:
    """The industry for a slug (pure; no database)."""
    check_slug(slug)
    base = resolve_industries_dir(industries_dir).resolve()
    key = (base, slug)
    if use_cache and key in _CACHE:
        return _CACHE[key]
    path = base / slug / INDUSTRY_FILENAME
    if not path.is_file():
        raise UnknownStylePackError(slug, f"no {INDUSTRY_FILENAME} at {path}")
    # Defense in depth: the resolved file must stay inside the industries dir.
    if not path.resolve().is_relative_to(base):
        raise UnknownStylePackError(slug, "invalid slug")
    module = import_module_from_path("agentbu_industry", slug, path)
    build = getattr(module, BUILD_FUNCTION, None)
    if not callable(build):
        raise UnknownStylePackError(slug, f"{path} does not expose {BUILD_FUNCTION}()")
    industry = build()
    if not isinstance(industry, Industry):
        raise UnknownStylePackError(slug, f"{BUILD_FUNCTION}() did not return an Industry")
    if industry.slug != slug:
        raise UnknownStylePackError(slug, f"industry slug {industry.slug!r} does not match folder {slug!r}")
    if use_cache:
        _CACHE[key] = industry
    return industry


def clear_industry_cache() -> None:
    _CACHE.clear()
