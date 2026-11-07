"""Style pack loader.

A business row carries an industry slug in ``businesses.style_pack``. The slug
``<industry>`` resolves to ``<apps dir>/<industry>/style/pack.py``, which must
expose ``build_pack() -> StylePack``. Packs are imported by file path, so the
loader knows no industry by name: a new industry only adds a folder.

Several packs coexist in one deployment. Packs are cached per (apps dir, slug);
there is no global "active pack" and no environment variable that selects one.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from contentbu.repository import MemoryRepository
from contentbu.seed import resolve_apps_dir
from contentbu.style.types import StylePack

PACK_FILENAME = "pack.py"
BUILD_FUNCTION = "build_pack"

_CACHE: dict[tuple[Path, str], StylePack] = {}


class UnknownStylePackError(LookupError):
    """The slug does not resolve to a usable style pack."""

    def __init__(self, slug: str, reason: str) -> None:
        super().__init__(f"unknown style pack {slug!r}: {reason}")
        self.slug = slug


def _check_slug(slug: str) -> None:
    if (
        not isinstance(slug, str)
        or not slug
        or slug in {".", ".."}
        or "/" in slug
        or "\\" in slug
        or "\x00" in slug
    ):
        raise UnknownStylePackError(str(slug), "invalid slug")


def _import_pack_module(slug: str, path: Path):
    # Unique module name per file so packs never collide in sys.modules.
    name = f"_contentbu_style_pack_{abs(hash(path))}_{slug.replace('-', '_')}"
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


def load_style_pack(
    slug: str, apps_dir: Path | str | None = None, *, use_cache: bool = True
) -> StylePack:
    """Return the style pack for an industry slug (pure; no database)."""
    _check_slug(slug)
    base = resolve_apps_dir(apps_dir).resolve()
    key = (base, slug)
    if use_cache and key in _CACHE:
        return _CACHE[key]

    style_dir = base / slug / "style"
    path = style_dir / PACK_FILENAME
    if not path.is_file():
        raise UnknownStylePackError(slug, f"no {PACK_FILENAME} at {path}")
    # Defense in depth: the resolved file must stay inside the apps dir.
    if not path.resolve().is_relative_to(base):
        raise UnknownStylePackError(slug, "invalid slug")

    module = _import_pack_module(slug, path)
    build = getattr(module, BUILD_FUNCTION, None)
    if not callable(build):
        raise UnknownStylePackError(
            slug, f"{path} does not expose {BUILD_FUNCTION}()"
        )
    pack = build()
    if not isinstance(pack, StylePack):
        raise UnknownStylePackError(
            slug, f"{BUILD_FUNCTION}() did not return a StylePack"
        )
    if pack.slug != slug:
        raise UnknownStylePackError(
            slug, f"pack slug {pack.slug!r} does not match folder {slug!r}"
        )
    if use_cache:
        _CACHE[key] = pack
    return pack


async def load_style_pack_for_business(
    session: AsyncSession,
    business_id: UUID,
    apps_dir: Path | str | None = None,
) -> StylePack:
    """Read ``businesses.style_pack`` for the business and return its pack."""
    slug = await MemoryRepository(session).get_style_pack_slug(business_id)
    return load_style_pack(slug, apps_dir)


def clear_style_pack_cache() -> None:
    _CACHE.clear()
