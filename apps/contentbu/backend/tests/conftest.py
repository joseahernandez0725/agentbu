"""Fixtures of this suite: the database, migrations and session fixtures of the base (``agentbu.testing.fixtures``).

``contentbu.models`` is imported first, as the plugin does at runtime, so every test sees the app's tables on the base's
metadata whatever the order the test modules are imported in.
"""
import contentbu.models  # noqa: F401
from agentbu.testing.fixtures import (  # noqa: F401
    db_session,
    engine,
    migrated_schema,
    session_factory,
    test_database_url,
)
