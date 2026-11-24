"""The lean-base move changed where ContentBu's code lives, and nothing else (lean-base spec, Requirements 9 to 11).

* ``Base.metadata``, with this app installed, equals the snapshot taken before the move (``tests/data/metadata_baseline.json``:
  tables, columns with type, nullability and server default, keys, checks, uniques, foreign keys, indexes).
* ``alembic check`` on a test database at the head reports no pending change, in this environment (where the app's models are
  registered on the base's metadata).
* ContentBu's models, schemas, repository, captions, post checks and claim resolution live in the app.
"""
from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

import contentbu.plugin  # noqa: F401  (registers the app's models on the base's metadata)
from agentbu.models import Base
from agentbu.testing.fixtures import ALEMBIC_DIR, alembic_env
from agentbu.testing.metadata_snapshot import differences, snapshot_metadata

BASELINE = Path(__file__).parent / "data" / "metadata_baseline.json"

MOVED_MODELS = ("Idea", "IdeaCapture", "ContentPost", "Claim", "AdvisoryFlag", "OwnerEdit")


def test_the_metadata_equals_the_baseline():
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    now = json.loads(json.dumps(snapshot_metadata(Base.metadata)))
    assert differences(baseline, now) == []


@pytest.mark.integration
def test_alembic_check_reports_no_pending_change_at_the_head(migrated_schema):
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", "db=test", "check"],
        cwd=ALEMBIC_DIR, env=alembic_env(), capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "No new upgrade operations detected" in proc.stdout + proc.stderr


def _alembic(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-x", "db=test", *args],
        cwd=ALEMBIC_DIR, env=alembic_env(), capture_output=True, text=True, timeout=180,
    )


@pytest.mark.integration
async def test_check_at_0007_reports_only_what_0008_adds(engine):
    """A database at production's head (``0007``) against the models of this environment: the only differences are the two
    tables and the one column that ``0008`` adds. So the move itself adds, changes and removes nothing."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    def compare(sync_connection):
        context = MigrationContext.configure(sync_connection, opts={"compare_type": True, "compare_server_default": True})
        return compare_metadata(context, Base.metadata)

    down = _alembic("downgrade", "0007")
    assert down.returncode == 0, down.stdout + down.stderr
    try:
        async with engine.connect() as connection:
            diff = await connection.run_sync(compare)
    finally:
        up = _alembic("upgrade", "head")
    assert up.returncode == 0, up.stdout + up.stderr

    def subject(op) -> str:
        kind = op[0]
        if kind == "add_table":
            return f"table {op[1].name}"
        if kind == "add_index":
            return f"table {op[1].table.name}"
        if kind == "add_column":
            return f"column {op[2]}.{op[3].name}"
        return f"other {op!r}"

    assert all(isinstance(op, tuple) and op[0] in {"add_table", "add_index", "add_column"} for op in diff), diff
    assert {subject(op) for op in diff} == {
        "table owner_handoffs",
        "table public_rate_events",
        "column business_profiles.public_info",
        # Added on purpose by revision 0009 (business-data, task 8): the rows a business's owner chose to send.
        "table transactions",
    }


def test_the_moved_models_live_in_the_app():
    models = importlib.import_module("contentbu.models")
    assert all(getattr(models, name).__module__ == "contentbu.models" for name in MOVED_MODELS)
    assert all(getattr(models, name).metadata is Base.metadata for name in MOVED_MODELS)


@pytest.mark.parametrize(
    ("module", "names"),
    [
        ("contentbu.captions", ("compose_caption",)),
        ("contentbu.postcheck", ("run_post_checks", "CheckPack")),
        ("contentbu.claims", ("resolve_claims", "resolve_claims_detailed")),
        ("contentbu.schemas", ("IdeaOut", "ContentPostOut", "AppSetupOut", "RawClaim", "RawPost")),
        ("contentbu.repository", ("ContentRepository", "IdeaInput", "PostInput", "StatusConflictError")),
    ],
)
def test_the_moved_code_lives_in_the_app(module, names):
    loaded = importlib.import_module(module)
    assert all(hasattr(loaded, n) for n in names)
