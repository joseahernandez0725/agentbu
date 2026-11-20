"""ContentBu style pack: the contract of a pack and how it is loaded.

A ContentBu style pack is the app's half of an industry. ``apps/contentbu/industries/<industry>/pack.py`` exposes
``build_pack(industry) -> StylePack``. It adds the networks, prompts, hard and advisory rules, first-person words,
capture inputs and check list to the industry's own capabilities (languages, rule data fields, required lines,
trade terms), which the pack delegates to the :class:`agentbu.style.types.Industry` it receives.

The loader imports pack files by path, so it knows no industry by name: a new industry only adds folders. Packs are
cached per (industries dir, industry dir, slug); there is no global "active pack".
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol, runtime_checkable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from contentbu.repository import ContentRepository
from agentbu.style.loader import (
    UnknownStylePackError,
    check_slug,
    import_module_from_path,
    load_industry_definition,
    resolve_industries_dir,
)
from agentbu.style.types import (
    AdvisoryRule,
    DeterministicCheck,
    Network,
    PromptTemplate,
)

CONTENTBU_INDUSTRIES_DIR_ENV = "CONTENTBU_INDUSTRIES_DIR"
# apps/contentbu/backend/contentbu/pack.py -> contentbu -> backend -> apps/contentbu -> industries
DEFAULT_CONTENTBU_INDUSTRIES_DIR = Path(__file__).resolve().parent.parent.parent / "industries"
PACK_FILENAME = "pack.py"
BUILD_FUNCTION = "build_pack"

@runtime_checkable
class StylePack(Protocol):
    slug: str
    generation_prompt: PromptTemplate
    idea_prompt: PromptTemplate
    classification_prompt: PromptTemplate
    review_prompt: PromptTemplate

    def network(self, slug: str) -> Network: ...

    def networks(self) -> dict[str, Network]: ...

    @property
    def deterministic_checks(self) -> list[DeterministicCheck]: ...

    @property
    def advisory_rules(self) -> list[AdvisoryRule]: ...

    # Optional capabilities (all have defaults, read through ``agentbu.style.capabilities``; the pack delegates the
    # industry ones to its industry):
    #   languages: tuple[str, ...]            languages the pack supports, in order; default ("en",). A post is written
    #                                         in a subset: the request's, else the profile's default, else all of them
    #   default_languages: tuple[str, ...]    languages of a post when neither the request nor the profile names any; default
    #                                         all of ``languages``
    #   hard_rules_for(rule_data) -> tuple[str, ...]  hard rules that depend on the business's rule data; default ``hard_rules``
    #   capture_inputs: tuple[str, ...]       capture screens, first is home; "photo" enables photo upload; default ("text",)
    #   rule_data_fields: tuple[RuleDataField, ...]   business data the rules need; default ()
    #   required_lines(rule_data) -> tuple[str, ...]  lines every text must contain; may raise RuleDataError; default ()
    #   trade_terms: frozenset[str]           capitalized words the photo guard allows; default empty


_CACHE: dict[tuple[Path, Path, str], StylePack] = {}


def resolve_contentbu_industries_dir(path: Path | str | None = None) -> Path:
    """Where the pack files are: the argument, else ``CONTENTBU_INDUSTRIES_DIR``, else the app's own folder."""
    if path is not None:
        return Path(path)
    env = os.environ.get(CONTENTBU_INDUSTRIES_DIR_ENV)
    return Path(env) if env else DEFAULT_CONTENTBU_INDUSTRIES_DIR


def load_style_pack(
    slug: str,
    contentbu_industries_dir: Path | str | None = None,
    *,
    use_cache: bool = True,
    industries_dir: Path | str | None = None,
) -> StylePack:
    """The ContentBu style pack of an industry slug (pure; no database).

    ``contentbu_industries_dir`` holds ``<slug>/pack.py``; ``industries_dir`` (the base's) holds
    ``<slug>/industry.py``. Each defaults to its environment variable, then its repository folder.
    """
    check_slug(slug)
    pack_base = resolve_contentbu_industries_dir(contentbu_industries_dir).resolve()
    base_dir = resolve_industries_dir(industries_dir).resolve()
    key = (pack_base, base_dir, slug)
    if use_cache and key in _CACHE:
        return _CACHE[key]
    path = pack_base / slug / PACK_FILENAME
    if not path.is_file():
        raise UnknownStylePackError(slug, f"no {PACK_FILENAME} at {path}")
    # Defense in depth: the resolved file must stay inside the industries dir.
    if not path.resolve().is_relative_to(pack_base):
        raise UnknownStylePackError(slug, "invalid slug")
    industry = load_industry_definition(slug, base_dir, use_cache=use_cache)
    module = import_module_from_path("contentbu_pack", slug, path)
    build = getattr(module, BUILD_FUNCTION, None)
    if not callable(build):
        raise UnknownStylePackError(slug, f"{path} does not expose {BUILD_FUNCTION}()")
    pack = build(industry)
    if not isinstance(pack, StylePack):
        raise UnknownStylePackError(slug, f"{BUILD_FUNCTION}() did not return a StylePack")
    if pack.slug != slug:
        raise UnknownStylePackError(slug, f"pack slug {pack.slug!r} does not match folder {slug!r}")
    if use_cache:
        _CACHE[key] = pack
    return pack


async def load_style_pack_for_business(
    session: AsyncSession,
    business_id: UUID,
    contentbu_industries_dir: Path | str | None = None,
) -> StylePack:
    """Read ``businesses.style_pack`` for the business and return its pack."""
    slug = await ContentRepository(session).get_style_pack_slug(business_id)
    return load_style_pack(slug, contentbu_industries_dir)


def clear_style_pack_cache() -> None:
    _CACHE.clear()


__all__ = [
    "BUILD_FUNCTION",
    "CONTENTBU_INDUSTRIES_DIR_ENV",
    "PACK_FILENAME",
    "StylePack",
    "UnknownStylePackError",
    "clear_style_pack_cache",
    "load_style_pack",
    "load_style_pack_for_business",
    "resolve_contentbu_industries_dir",
]
