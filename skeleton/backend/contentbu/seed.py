"""Business seed loader.

Loads ``apps/<industry>/businesses/<business>/profile.json`` into the database
as a Business plus its Business_Profile. The loader is generic: it knows no
industry or business by name; any folder under ``apps/<industry>/businesses/``
that has a ``profile.json`` loads the same way.

Usage (from ``skeleton/backend``)::

    python -m contentbu.seed --industry professional-services --business contabu
    python -m contentbu.seed --industry professional-services   # every business

Idempotent: a business is identified by (``style_pack``, profile ``name``), so
running it again updates the existing rows instead of adding new ones. The
apps directory defaults to ``<repo root>/apps`` and can be overridden with
``--apps-dir`` or the ``CONTENTBU_APPS_DIR`` environment variable. The database
is ``DATABASE_URL`` from Settings.

Exit code is non-zero (with a clear message on stderr) when a file is missing,
is not valid JSON, fails validation, or its ``style_pack`` does not equal the
industry folder name.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from contentbu.config import BACKEND_DIR
from contentbu.profile_rules import find_todo_markers, validate_default_languages, validate_rule_data
from contentbu.repository import BusinessProfileInput, MemoryRepository
from contentbu.schemas import ProfileFields

# skeleton/backend -> skeleton -> repo root
DEFAULT_APPS_DIR = BACKEND_DIR.parent.parent / "apps"
APPS_DIR_ENV = "CONTENTBU_APPS_DIR"
PROFILE_FILENAME = "profile.json"


class SeedError(Exception):
    """A seed file is missing, malformed, invalid or inconsistent."""


class SeedFile(BaseModel):
    """Shape of ``profile.json``: ``{"style_pack": str, "profile": {...}}``."""

    model_config = ConfigDict(extra="forbid")

    style_pack: str
    profile: ProfileFields


@dataclass(frozen=True)
class SeedResult:
    industry: str
    business: str  # folder name
    business_id: UUID
    name: str
    created: bool


def resolve_apps_dir(apps_dir: Path | str | None = None) -> Path:
    if apps_dir is not None:
        return Path(apps_dir)
    env = os.environ.get(APPS_DIR_ENV)
    return Path(env) if env else DEFAULT_APPS_DIR


def _check_segment(kind: str, value: str) -> None:
    if not value or value in {".", ".."} or "/" in value or "\\" in value:
        raise SeedError(f"invalid {kind} name: {value!r}")


def discover_businesses(industry: str, apps_dir: Path) -> list[str]:
    """Folder names under ``apps/<industry>/businesses/`` that have a profile.json."""
    _check_segment("industry", industry)
    root = apps_dir / industry / "businesses"
    if not root.is_dir():
        raise SeedError(f"no businesses directory: {root}")
    names = sorted(
        p.name for p in root.iterdir() if (p / PROFILE_FILENAME).is_file()
    )
    if not names:
        raise SeedError(f"no {PROFILE_FILENAME} found under {root}")
    return names


def read_seed_file(industry: str, business: str, apps_dir: Path) -> SeedFile:
    """Read and validate one profile file; raise :class:`SeedError` if bad."""
    _check_segment("industry", industry)
    _check_segment("business", business)
    path = apps_dir / industry / "businesses" / business / PROFILE_FILENAME
    if not path.is_file():
        raise SeedError(f"profile file not found: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SeedError(f"{path}: cannot read JSON: {exc}") from exc
    try:
        seed = SeedFile.model_validate(raw)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        raise SeedError(f"{path}: invalid profile file: {details}") from exc
    if seed.style_pack != industry:
        raise SeedError(
            f"{path}: style_pack {seed.style_pack!r} does not match "
            f"industry folder {industry!r}"
        )
    # A TODO marker means the owner has not filled a value: refuse before any database work. Paths only.
    todo_paths = find_todo_markers(raw)
    if todo_paths:
        raise SeedError(
            f"{path}: fill these values before seeding (TODO markers): {', '.join(todo_paths)}"
        )
    # The industry's pack declares which rule data it needs. Imported lazily: the loader imports this module.
    from contentbu.style.loader import UnknownStylePackError, load_style_pack

    try:
        pack = load_style_pack(industry, apps_dir)
    except UnknownStylePackError as exc:
        if seed.profile.rule_data or seed.profile.default_languages:
            # Rule data and languages cannot be validated without the pack that declares them.
            raise SeedError(f"{path}: cannot validate rule_data or default_languages: {exc}") from exc
        return seed  # no pack yet and nothing to validate: the profile alone is valid
    language_issues = validate_default_languages(pack, seed.profile.default_languages)
    if language_issues:
        raise SeedError(f"{path}: profile.default_languages: {language_issues[0].message}")
    issues = validate_rule_data(pack, seed.profile.rule_data)
    if issues:
        listing = "; ".join(f"profile.rule_data.{i.field}: {i.message}" for i in issues)
        raise SeedError(f"{path}: invalid rule data: {listing}")
    return seed


async def load_business(
    session: AsyncSession, industry: str, business: str, apps_dir: Path
) -> SeedResult:
    seed = read_seed_file(industry, business, apps_dir)
    p = seed.profile
    row, _, created = await MemoryRepository(session).upsert_business_profile(
        seed.style_pack,
        BusinessProfileInput(
            name=p.name,
            description=p.description,
            audience=tuple(p.audience),
            topics=tuple(p.topics),
            trusted_sources=tuple(p.trusted_sources),
            voice_samples=tuple(p.voice_samples),
            hard_rules=tuple(p.hard_rules),
            timezone=p.timezone,
            rule_data=dict(p.rule_data),
            owner_language=p.owner_language,
            business_facts=p.business_facts.as_dict(),
            default_languages=tuple(p.default_languages),
        ),
    )
    return SeedResult(industry, business, row.id, p.name, created)


async def load_industry(
    session: AsyncSession,
    industry: str,
    business: str | None = None,
    apps_dir: Path | str | None = None,
) -> list[SeedResult]:
    """Load one business, or every business of the industry when ``business`` is None.

    All files are validated before anything is written, so a bad file in the
    set fails the run without a partial load.
    """
    base = resolve_apps_dir(apps_dir)
    names = [business] if business else discover_businesses(industry, base)
    for name in names:
        read_seed_file(industry, name, base)
    return [await load_business(session, industry, n, base) for n in names]


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m contentbu.seed",
        description="Load business profiles from apps/<industry>/businesses/.",
    )
    parser.add_argument("--industry", required=True, help="industry folder slug")
    parser.add_argument(
        "--business", help="business folder name (omit to load every business)"
    )
    parser.add_argument(
        "--apps-dir", help=f"apps directory (default: repo apps/, or ${APPS_DIR_ENV})"
    )
    return parser.parse_args(argv)


async def _run(args: argparse.Namespace) -> list[SeedResult]:
    from contentbu.config import get_settings

    engine = create_async_engine(get_settings().DATABASE_URL)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            return await load_industry(
                session, args.industry, args.business, args.apps_dir
            )
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        results = asyncio.run(_run(args))
    except SeedError as exc:
        print(f"seed failed: {exc}", file=sys.stderr)
        return 1
    for r in results:
        verb = "created" if r.created else "updated"
        print(f"{verb} {r.industry}/{r.business} ({r.name}) id={r.business_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
