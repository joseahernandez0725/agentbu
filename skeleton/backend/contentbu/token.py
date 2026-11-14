"""CLI: issue, list and revoke access tokens (capture spec, Requirement 7).

    python -m contentbu.token issue  --business <uuid> --label mcp|extension|pwa
    python -m contentbu.token list   --business <uuid>
    python -m contentbu.token revoke --token-id <uuid>

``issue`` prints the token on stdout, once, and a one-line warning on stderr. ``list``
shows label, created, last used and status; it never shows a token value or hash.
There are no owner accounts yet, so this is how tokens are managed.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Callable, Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from contentbu.auth.tokens import LABELS, TokenRepository
from contentbu.models import Business

SessionFactory = Callable[[], AsyncSession]


def _uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a valid id: {value!r}") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m contentbu.token", description="Manage ContentBu access tokens."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    issue = sub.add_parser("issue", help="create a token and print it once")
    issue.add_argument("--business", required=True, type=_uuid)
    issue.add_argument("--label", required=True, choices=LABELS)
    ls = sub.add_parser("list", help="show a business's tokens (never the values)")
    ls.add_argument("--business", required=True, type=_uuid)
    revoke = sub.add_parser("revoke", help="revoke one token")
    revoke.add_argument("--token-id", required=True, type=_uuid)
    return parser


def _fmt(moment) -> str:
    return moment.strftime("%Y-%m-%d %H:%M") if moment else "never"


async def run(args: argparse.Namespace, factory: SessionFactory) -> int:
    async with factory() as session:
        tokens = TokenRepository(session)
        if args.command == "issue":
            exists = await session.scalar(select(Business.id).where(Business.id == args.business))
            if exists is None:
                print("error: no such business", file=sys.stderr)
                return 1
            issued = await tokens.issue(args.business, args.label)
            print("This token is shown only once. Store it now.", file=sys.stderr)
            print(f"id: {issued.token_id}", file=sys.stderr)
            print(issued.token)
            return 0
        if args.command == "list":
            rows = await tokens.list_for_business(args.business)
            if not rows:
                print("no tokens")
                return 0
            print(f"{'id':36}  {'label':9}  {'created':16}  {'last used':16}  status")
            for t in rows:
                print(
                    f"{t.token_id}  {t.label:9}  {_fmt(t.created_at):16}  "
                    f"{_fmt(t.last_used_at):16}  {t.status}"
                )
            return 0
        if args.command == "revoke":
            if not await tokens.revoke(args.token_id):
                print("error: no such token", file=sys.stderr)
                return 1
            print("revoked")
            return 0
    return 2  # pragma: no cover - argparse requires a command


async def _main(args: argparse.Namespace) -> int:
    from contentbu.config import get_settings

    engine = create_async_engine(get_settings().DATABASE_URL)
    try:
        return await run(args, async_sessionmaker(engine, expire_on_commit=False))
    finally:
        await engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    return asyncio.run(_main(build_parser().parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
