"""Business seed loader.

Loads ``<industries dir>/<industry>/businesses/<business>/profile.json`` into the database
as a Business plus its Business_Profile. The loader is generic: it knows no
industry or business by name; any folder under ``<industry>/businesses/``
that has a ``profile.json`` loads the same way. It needs only the industry half
(``industry.py``), not any app.

Usage (from a backend folder with the settings file)::

    python -m agentbu.seed --industry professional-services --business contabu
    python -m agentbu.seed --industry professional-services   # every business

Idempotent: a business is identified by (``style_pack``, profile ``name``), so
running it again updates the existing rows instead of adding new ones. The
industries directory defaults to ``agentbu/industries`` of the repository and can be overridden with
``--industries-dir`` (``--apps-dir`` still works) or the ``AGENTBU_INDUSTRIES_DIR`` environment variable (the
old name ``CONTENTBU_APPS_DIR`` is read when that is unset). The database is ``DATABASE_URL`` from Settings.

A business folder may also hold ``transactions.csv`` (``date,amount,category,description,row_key``: one invented year of business rows,
already cleaned, the amount signed in dollars). It is stored with the same checks and the same replace-not-add statement as the route
``POST /api/transactions`` (``agentbu.transactions``), so loading it twice stores each row once. A row with a card, an account number,
an email or a phone in its description, a bad key or a bad date refuses the whole run before anything is written. The loader never
prints a description or an amount.

Exit code is non-zero (with a clear message on stderr) when a file is missing,
is not valid JSON, fails validation, or its ``style_pack`` does not equal the
industry folder name.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from agentbu.profile_rules import find_todo_markers, validate_default_languages, validate_rule_data
from agentbu.repository import BusinessProfileInput, MemoryRepository
from agentbu.schemas import ProfileFields
from agentbu.style.loader import (
    DEFAULT_INDUSTRIES_DIR,
    INDUSTRIES_DIR_ENV,
    UnknownStylePackError,
    load_industry_definition,
    resolve_industries_dir,
)
from agentbu.transactions import (
    InvalidTransactionError,
    TransactionRow,
    UpsertCounts,
    upsert_transactions,
    validate_row,
    validate_rows,
)

PROFILE_FILENAME = "profile.json"
TRANSACTIONS_FILENAME = "transactions.csv"
TRANSACTIONS_HEADER = ["date", "amount", "category", "description", "row_key"]
_AMOUNT = re.compile(r"(-?)([0-9]{1,7})\.([0-9]{2})")
_CATEGORY = re.compile(r"[a-z]{2,20}")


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
    #: What the business's ``transactions.csv`` stored, or ``None`` when the business has no such file.
    transactions: UpsertCounts | None = None


def _check_segment(kind: str, value: str) -> None:
    if not value or value in {".", ".."} or "/" in value or "\\" in value:
        raise SeedError(f"invalid {kind} name: {value!r}")


def discover_businesses(industry: str, industries_dir: Path) -> list[str]:
    """Folder names under ``<industries dir>/<industry>/businesses/`` that have a profile.json."""
    _check_segment("industry", industry)
    root = industries_dir / industry / "businesses"
    if not root.is_dir():
        raise SeedError(f"no businesses directory: {root}")
    names = sorted(
        p.name for p in root.iterdir() if (p / PROFILE_FILENAME).is_file()
    )
    if not names:
        raise SeedError(f"no {PROFILE_FILENAME} found under {root}")
    return names


def read_seed_file(industry: str, business: str, industries_dir: Path) -> SeedFile:
    """Read and validate one profile file; raise :class:`SeedError` if bad."""
    _check_segment("industry", industry)
    _check_segment("business", business)
    path = industries_dir / industry / "businesses" / business / PROFILE_FILENAME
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
    # The industry declares which rule data it needs.

    try:
        pack = load_industry_definition(industry, industries_dir)
    except UnknownStylePackError as exc:
        if seed.profile.rule_data or seed.profile.default_languages:
            # Rule data and languages cannot be validated without the industry that declares them.
            raise SeedError(f"{path}: cannot validate rule_data or default_languages: {exc}") from exc
        return seed  # no industry file yet and nothing to validate: the profile alone is valid
    language_issues = validate_default_languages(pack, seed.profile.default_languages)
    if language_issues:
        raise SeedError(f"{path}: profile.default_languages: {language_issues[0].message}")
    issues = validate_rule_data(pack, seed.profile.rule_data)
    if issues:
        listing = "; ".join(f"profile.rule_data.{i.field}: {i.message}" for i in issues)
        raise SeedError(f"{path}: invalid rule data: {listing}")
    return seed


def _parse_amount(text: str) -> int | None:
    """A signed amount written as dollars and exactly two decimals ("-1234.56"), as integer cents; ``None`` if it is not one or is zero."""
    m = _AMOUNT.fullmatch(text)
    if m is None:
        return None
    cents = int(m.group(2)) * 100 + int(m.group(3))
    if cents == 0:
        return None
    return -cents if m.group(1) else cents


def read_transactions_file(industry: str, business: str, industries_dir: Path) -> list[TransactionRow] | None:
    """Read and validate the business's ``transactions.csv``; ``None`` when the business has none.

    The file holds one invented year of rows that are ALREADY cleaned: ``date,amount,category,description,row_key``, the amount signed in
    dollars, the Row_Key made by the client's module for the same bank row. Every row goes through the base's own checks (the ones a
    client's request meets: a date in range, a valid key, a cleaned description with no Code_Layer_Item), so a file with a card number,
    an account number, an email or a phone in a description is refused. Nothing here echoes a value: a failure names the line only.
    Raises :class:`SeedError`.
    """
    _check_segment("industry", industry)
    _check_segment("business", business)
    path = industries_dir / industry / "businesses" / business / TRANSACTIONS_FILENAME
    if not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8", newline="") as fh:
            table = list(csv.reader(fh))
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise SeedError(f"{path}: cannot read the transactions file: {type(exc).__name__}") from None
    if not table or table[0] != TRANSACTIONS_HEADER:
        raise SeedError(f"{path}: the header must be {','.join(TRANSACTIONS_HEADER)}")
    rows: list[TransactionRow] = []
    for line, cells in enumerate(table[1:], start=2):
        if len(cells) != len(TRANSACTIONS_HEADER):
            raise SeedError(f"{path}:{line}: expected {len(TRANSACTIONS_HEADER)} columns")
        date_text, amount_text, category, description, row_key = cells
        try:
            date = dt.date.fromisoformat(date_text)
        except ValueError:
            raise SeedError(f"{path}:{line}: the date is not YYYY-MM-DD") from None
        cents = _parse_amount(amount_text)
        if cents is None:
            raise SeedError(f"{path}:{line}: the amount is not dollars with two decimals, or it is zero")
        if not _CATEGORY.fullmatch(category):
            raise SeedError(f"{path}:{line}: the category is not a lowercase word")
        row = TransactionRow(row_key, date, "out" if cents < 0 else "in", cents, description)
        try:
            validate_row(row)
        except InvalidTransactionError as exc:
            raise SeedError(f"{path}:{line}: {exc}") from None
        rows.append(row)
    try:
        validate_rows(rows)
    except InvalidTransactionError as exc:
        raise SeedError(f"{path}: {exc}") from None
    return rows


async def load_business(
    session: AsyncSession, industry: str, business: str, industries_dir: Path
) -> SeedResult:
    seed = read_seed_file(industry, business, industries_dir)
    transactions = read_transactions_file(industry, business, industries_dir)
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
            public_info=p.public_info.as_dict() if p.public_info is not None else None,
        ),
    )
    counts = await upsert_transactions(session, row.id, transactions) if transactions is not None else None
    return SeedResult(industry, business, row.id, p.name, created, counts)


async def load_industry(
    session: AsyncSession,
    industry: str,
    business: str | None = None,
    industries_dir: Path | str | None = None,
) -> list[SeedResult]:
    """Load one business, or every business of the industry when ``business`` is None.

    All files are validated before anything is written, so a bad file in the
    set fails the run without a partial load.
    """
    base = resolve_industries_dir(industries_dir)
    names = [business] if business else discover_businesses(industry, base)
    for name in names:
        read_seed_file(industry, name, base)
        read_transactions_file(industry, name, base)
    return [await load_business(session, industry, n, base) for n in names]


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m agentbu.seed",
        description="Load business profiles from <industries dir>/<industry>/businesses/.",
    )
    parser.add_argument("--industry", required=True, help="industry folder slug")
    parser.add_argument(
        "--business", help="business folder name (omit to load every business)"
    )
    parser.add_argument(
        "--industries-dir",
        "--apps-dir",
        dest="industries_dir",
        help=f"industries directory (default: agentbu/industries of the repository, or ${INDUSTRIES_DIR_ENV})",
    )
    return parser.parse_args(argv)


async def _run(args: argparse.Namespace) -> list[SeedResult]:
    from agentbu.config import get_settings

    engine = create_async_engine(get_settings().DATABASE_URL)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            return await load_industry(
                session, args.industry, args.business, args.industries_dir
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
        line = f"{verb} {r.industry}/{r.business} ({r.name}) id={r.business_id}"
        if r.transactions is not None:
            t = r.transactions
            line += f" transactions: stored={t.stored} replaced={t.replaced} unchanged={t.unchanged}"
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
