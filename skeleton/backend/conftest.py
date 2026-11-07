"""Shared pytest fixtures and configuration for ContentBu backend tests.

The test database connection is configured via ``TEST_DATABASE_URL`` (read
through ``contentbu.config``, so it may come from the environment or ``.env``;
a separate database that tests are free to wipe).
Fixtures use SQLAlchemy 2.0 async with ``asyncpg`` and are structured so
that future tasks can extend them with model metadata and table
creation/teardown.
"""

from __future__ import annotations

import os

import pytest
from hypothesis import HealthCheck, settings
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from contentbu.config import DatabaseTestSettings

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
        pytest.skip("TEST_DATABASE_URL not set")
    return url


# ---------------------------------------------------------------------------
# Engine / session fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def test_database_url() -> str:
    """The test database URL read from the environment."""
    return _get_test_database_url()


@pytest.fixture(scope="session")
async def engine(test_database_url: str):
    """Session-scoped async engine for the test database.

    Uses ``asyncpg`` via SQLAlchemy 2.0 async.  The engine is created once
    per test session and disposed when the session ends.
    """
    engine = create_async_engine(test_database_url, echo=False, pool_pre_ping=True)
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
