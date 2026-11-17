"""Check that a PostgreSQL provider works with the backend, on a THROWAWAY database (deployment spec, task 3.3).

The owner runs this on their own machine with the throwaway database's URL in ``CHECK_DATABASE_URL`` (typed at the prompt
of the shell, never written to a file or the chat). The script never prints the URL or the password.

    read -rs CHECK_DATABASE_URL && export CHECK_DATABASE_URL        # paste the URL, press Enter (nothing is echoed)
    apps/contentbu/backend/.venv/bin/python deploy/check_database.py                  # 1. before the migrations: URL form, version, bytea
    (cd agentbu/backend && ALEMBIC_DATABASE_URL="$CHECK_DATABASE_URL" .venv/bin/alembic upgrade head)   # 2.
    apps/contentbu/backend/.venv/bin/python deploy/check_database.py --after-migrate  # 3. tables and the migration head

It refuses a database whose name does not end in ``_check``, so it can never touch production.
"""
from __future__ import annotations

import asyncio
import os
import sys
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import create_async_engine

ENV_VAR = "CHECK_DATABASE_URL"
MIN_VERSION = 16


@dataclass(frozen=True)
class UrlReport:
    """What can be said about a URL without connecting. Holds no secret."""

    problems: list[str]
    warnings: list[str]


def inspect_url(raw: str) -> UrlReport:
    """Static checks of the URL form. The returned text never contains the password or the host."""
    problems: list[str] = []
    warnings: list[str] = []
    try:
        url = make_url(raw)
    except Exception:  # sqlalchemy's message can echo part of the URL
        return UrlReport(["the value is not a database URL"], [])
    if url.drivername != "postgresql+asyncpg":
        problems.append("the scheme must be postgresql+asyncpg:// (the backend uses asyncpg)")
    name = url.database or ""
    if not name.endswith("_check"):
        problems.append("the database name must end in _check (a throwaway database), so production is never touched")
    query = dict(url.query)
    if "sslmode" in query:
        problems.append("use ssl=require, not sslmode=require (asyncpg does not know sslmode)")
    if "channel_binding" in query:
        problems.append("remove channel_binding=... from the URL (asyncpg does not know it)")
    host = url.host or ""
    if str(query.get("ssl", "")).lower() not in {"require", "verify-ca", "verify-full", "true"} and not host.startswith("/"):
        if host not in {"localhost", "127.0.0.1", "::1"} and not url.query.get("host"):
            problems.append("add ?ssl=require to a remote database URL")
    if "-pooler" in host:
        problems.append("this is a pooled (PgBouncer) host: use the direct connection string, without -pooler")
    if not url.password and not url.query.get("host"):
        warnings.append("the URL has no password")
    return UrlReport(problems, warnings)


def parse_major(version_text: str) -> int:
    """``'18.1 (...)'`` -> 18."""
    head = version_text.strip().split(" ", 1)[0]
    return int(head.split(".", 1)[0])


async def _run(url: URL, after_migrate: bool) -> list[str]:
    failures: list[str] = []
    engine = create_async_engine(url, pool_pre_ping=True)
    try:
        async with engine.connect() as conn:
            version = (await conn.execute(text("SHOW server_version"))).scalar_one()
            print(f"server version: {version}")
            if parse_major(version) < MIN_VERSION:
                failures.append(f"PostgreSQL {MIN_VERSION} or newer is required")
            ssl_on = (await conn.execute(text("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()"))).scalar()
            # The URL check above already refuses a remote URL without ssl=require, so the client side is encrypted. This line only
            # reports what the server sees: on Neon the server sits behind a TLS proxy and shows "no" even on an encrypted link.
            print(f"TLS between the client and the server: required by the URL (ssl=require); the server itself reports {'yes' if ssl_on else 'no (normal behind Neon\'s TLS proxy)'}")
            # Prepared statements run twice (a pooler in transaction mode breaks the second use) and a 1 MiB bytea
            # round trip (photos live in a bytea column).
            for _ in range(3):
                assert (await conn.execute(text("SELECT CAST(:n AS integer)"), {"n": 1})).scalar_one() == 1
            await conn.execute(text("CREATE TEMP TABLE _photo_probe (data bytea)"))
            payload = os.urandom(1_048_576)
            await conn.execute(text("INSERT INTO _photo_probe VALUES (:d)"), {"d": payload})
            stored = (await conn.execute(text("SELECT data FROM _photo_probe"))).scalar_one()
            if bytes(stored) != payload:
                failures.append("a 1 MiB bytea value did not round trip")
            else:
                print("1 MiB bytea round trip: ok")
            await conn.rollback()
            if after_migrate:
                tables = (
                    await conn.execute(text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'"))
                ).scalar_one()
                head = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalars().all()
                print(f"tables in schema public: {tables}")
                print(f"migration head: {', '.join(head) or 'none'}")
                if not head:
                    failures.append("alembic_version is empty: run alembic upgrade head first")
    except Exception as exc:  # report the kind of error, never its text (it can hold the host or user)
        failures.append(f"could not complete the check: {type(exc).__name__}")
    finally:
        await engine.dispose()
    return failures


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    raw = os.environ.get(ENV_VAR, "")
    if not raw:
        print(f"check_database: set {ENV_VAR} (see the top of this file)", file=sys.stderr)
        return 2
    report = inspect_url(raw)
    for warning in report.warnings:
        print(f"check_database: warning: {warning}")
    for problem in report.problems:
        print(f"check_database: {problem}", file=sys.stderr)
    if report.problems:
        return 1
    failures = asyncio.run(_run(make_url(raw), "--after-migrate" in args))
    for failure in failures:
        print(f"check_database: {failure}", file=sys.stderr)
    if not failures:
        print("check_database: ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
