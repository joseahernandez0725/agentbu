"""Shared pytest fixtures for the backend test suites (the base's and every app's).

A suite loads them from its ``conftest.py``: ``from agentbu.testing.fixtures import *``.

The test database connection is configured via ``TEST_DATABASE_URL`` (read
through ``agentbu.config``, so it may come from the environment or the settings file;
a separate database that tests are free to wipe).
Fixtures use SQLAlchemy 2.0 async with ``asyncpg``.

Schema lifecycle: the session-scoped ``migrated_schema`` fixture runs
``alembic -x db=test downgrade base`` then ``upgrade head`` (a clean slate even
after an aborted run) before the first DB test, and ``downgrade base`` at the
end, even when tests fail. Alembic runs in a subprocess because ``env.py`` calls
``asyncio.run``, which cannot run inside pytest's session event loop. No manual
migration step is needed; without ``TEST_DATABASE_URL`` DB tests skip.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from agentbu.config import DatabaseTestSettings, describe_env_file

# ---------------------------------------------------------------------------
# Hypothesis settings — at least 100 examples for property-based tests
# ---------------------------------------------------------------------------

settings.register_profile(
    "dev",
    max_examples=100,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "ci",
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def _get_test_database_url() -> str:
    """Return ``TEST_DATABASE_URL`` (env or ``.env``) or skip if it is not set."""
    url = DatabaseTestSettings().TEST_DATABASE_URL
    if not url:
        pytest.skip(f"TEST_DATABASE_URL not set; {describe_env_file()}")
    # The schema fixture runs ``downgrade base``: never point it at a real database.
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        pytest.exit(f"TEST_DATABASE_URL must name a *_test database, got {name!r}", 2)
    return url


# ---------------------------------------------------------------------------
# Engine / session fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def test_database_url() -> str:
    """The test database URL read from the environment."""
    return _get_test_database_url()


# The folder with ``alembic.ini``: agentbu/backend/agentbu/testing/fixtures.py -> testing -> agentbu -> backend.
ALEMBIC_DIR = Path(__file__).resolve().parents[2]


def _alembic(*args: str) -> None:
    """Run ``python -m alembic -x db=test <args>`` in a fresh process."""
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", "db=test", *args],
        cwd=ALEMBIC_DIR,
        # The test database URL travels in the environment, so Alembic needs no settings file of its own.
        env=alembic_env(),
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"alembic {' '.join(args)} failed:\n{proc.stdout}\n{proc.stderr}"
        )


@pytest.fixture(scope="session")
def migrated_schema(test_database_url: str):
    """Create the schema from the migrations, and drop it afterwards."""
    _alembic("downgrade", "base")  # clear any stale schema from an aborted run
    try:
        _alembic("upgrade", "head")
        yield
    finally:
        _alembic("downgrade", "base")


def _fast_local_connect_args(url: str) -> dict:
    """Test-only speedups for a database on this machine: no TLS (asyncpg negotiates it by default and
    it cost about a third of the suite's time) and no wait for the disk flush at commit. Neither changes
    what a test observes; the test database is disposable. A remote database keeps the defaults."""
    if make_url(url).host not in ("localhost", "127.0.0.1", "::1"):
        return {}
    return {"ssl": False, "server_settings": {"synchronous_commit": "off"}}


@pytest.fixture(scope="session")
async def engine(test_database_url: str, migrated_schema):
    """Session-scoped async engine for the test database.

    Uses ``asyncpg`` via SQLAlchemy 2.0 async.  The engine is created once
    per test session and disposed when the session ends.
    """
    engine = create_async_engine(test_database_url, echo=False, connect_args=_fast_local_connect_args(test_database_url))
    yield engine
    await engine.dispose()


@pytest.fixture(scope="session")
async def session_factory(engine):
    """Session-scoped async session factory bound to the test engine.

    Future tasks can extend the session setup (e.g. bind model metadata,
    create/drop tables) by overriding or parametrising this fixture.
    """
    return async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


@pytest.fixture
async def db_session(session_factory):
    """Function-scoped async DB session for a single test.

    The session is rolled back after the test so that tests do not see each
    other's data.  Tests that need table DDL should depend on a fixture that
    creates schema (added in task 2.x once models exist).
    """
    async with session_factory() as session:
        yield session
        await session.rollback()


def alembic_env() -> dict[str, str]:
    """The environment for an Alembic subprocess: the test database URL travels in it."""
    return {**os.environ, "TEST_DATABASE_URL": DatabaseTestSettings().TEST_DATABASE_URL or ""}
