"""Alembic environment (async engine).

Runs migrations on the same async stack as the app (``asyncpg`` through
``async_engine_from_config``).

Database URL resolution, first match wins:

1. ``-x url=postgresql+asyncpg://...``  (explicit URL on the command line)
2. ``-x db=test``                       (``TEST_DATABASE_URL`` from env / ``.env``)
3. ``ALEMBIC_DATABASE_URL`` environment variable
4. ``DATABASE_URL`` from env / ``.env``

Only the database URLs are read, so the full ``Settings`` (which requires
``NEBIUS_API_KEY``) is never needed to run migrations.
"""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from pydantic_settings import SettingsConfigDict
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from contentbu.config import ENV_FILE, DatabaseTestSettings
from contentbu.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


class _DatabaseUrls(DatabaseTestSettings):
    """Only the URLs; every other variable is ignored."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore"
    )

    DATABASE_URL: str | None = None


def _resolve_url() -> str:
    x_args = context.get_x_argument(as_dictionary=True)
    if x_args.get("url"):
        return x_args["url"]

    urls = _DatabaseUrls()
    if x_args.get("db") == "test":
        if not urls.TEST_DATABASE_URL:
            raise RuntimeError("-x db=test given but TEST_DATABASE_URL is not set")
        return urls.TEST_DATABASE_URL

    url = os.environ.get("ALEMBIC_DATABASE_URL") or urls.DATABASE_URL
    if not url:
        raise RuntimeError(
            "No database URL. Use -x url=..., -x db=test, or set "
            "ALEMBIC_DATABASE_URL / DATABASE_URL."
        )
    return url


def run_migrations_offline() -> None:
    """Emit SQL to stdout without connecting."""
    context.configure(
        url=_resolve_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _resolve_url()
    connectable = async_engine_from_config(
        section, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
