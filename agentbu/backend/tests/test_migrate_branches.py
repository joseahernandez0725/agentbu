"""An app's own tables live in its own Alembic branch, run by ``agentbu.migrate`` (lean-base spec, Requirements 10.6 and 10.7).

A throwaway plugin with a ``migrations_dir`` holding one revision (its own branch label, ``down_revision = None``,
``depends_on = "0007"``) proves the mechanism on the test database: ``upgrade heads`` creates its table, ``heads`` shows two heads,
a downgrade of that branch alone removes it, and no table of the base's chain changes. The base's chain alone is untouched by the
wrapper, and ``env.py`` refuses a comparison when no app is installed.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory

from agentbu.migrate import BASE_VERSIONS, build_config, version_locations
from agentbu.plugin import discover_plugins
from agentbu.testing.fixtures import ALEMBIC_DIR, alembic_env
from agentbu.testing.metadata_snapshot import differences, snapshot_database

BRANCH = "zzbranch"
REVISION = '''"""A throwaway branch's only revision (test of agentbu.migrate)."""
import sqlalchemy as sa
from alembic import op

revision = "zz01"
down_revision = None
branch_labels = ("zzbranch",)
depends_on = "0007"


def upgrade() -> None:
    op.create_table("zz_branch_probe", sa.Column("id", sa.Integer, primary_key=True))


def downgrade() -> None:
    op.drop_table("zz_branch_probe")
'''
RUNNER = '''import sys
from pathlib import Path

from agentbu.migrate import main


class Plugin:
    name = "zzbranch"
    migrations_dir = Path(sys.argv[1])


main(sys.argv[2:], plugins=[Plugin()])
'''


class _Plugin:
    name = BRANCH

    def __init__(self, folder: Path) -> None:
        self.migrations_dir = folder


@pytest.fixture
def branch(tmp_path: Path) -> Path:
    folder = tmp_path / BRANCH / "versions"
    folder.mkdir(parents=True)
    (folder / "zz01_probe.py").write_text(REVISION, encoding="utf-8")
    (tmp_path / "runner.py").write_text(RUNNER, encoding="utf-8")
    return folder


def _migrate(tmp_path: Path, folder: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(tmp_path / "runner.py"), str(folder), "-x", "db=test", *args],
        cwd=ALEMBIC_DIR, env=alembic_env(), capture_output=True, text=True, timeout=180,
    )


def test_the_wrapper_adds_each_app_folder_after_the_base_and_skips_a_missing_one(tmp_path, branch):
    missing = _Plugin(tmp_path / "nowhere")
    assert version_locations([]) == [BASE_VERSIONS]
    assert version_locations([_Plugin(branch), missing]) == [BASE_VERSIONS, branch]


def test_the_base_chain_alone_has_one_head_and_a_branch_adds_its_own(branch):
    assert ScriptDirectory.from_config(build_config([])).get_heads() == ["0009"]
    script = ScriptDirectory.from_config(build_config([_Plugin(branch)]))
    assert set(script.get_heads()) == {"0009", "zz01"}
    assert script.get_revision("zz01").branch_labels == {BRANCH}


@pytest.mark.integration
async def test_app_branch(engine, tmp_path, branch):
    async with engine.connect() as connection:
        before = json.loads(json.dumps(await connection.run_sync(snapshot_database)))

    up = _migrate(tmp_path, branch, "upgrade", "heads")
    assert up.returncode == 0, up.stdout + up.stderr
    try:
        async with engine.connect() as connection:
            during = json.loads(json.dumps(await connection.run_sync(snapshot_database)))
            versions = set((await connection.exec_driver_sql("SELECT version_num FROM alembic_version")).scalars())
        assert "zz_branch_probe" in during["tables"]
        assert versions == {"0009", "zz01"}
        during["tables"].pop("zz_branch_probe")
        assert differences(before, during) == []  # no table of the base's chain changed
    finally:
        down = _migrate(tmp_path, branch, "downgrade", f"{BRANCH}@base")
    assert down.returncode == 0, down.stdout + down.stderr

    async with engine.connect() as connection:
        after = json.loads(json.dumps(await connection.run_sync(snapshot_database)))
        versions = set((await connection.exec_driver_sql("SELECT version_num FROM alembic_version")).scalars())
    assert versions == {"0009"}
    assert differences(before, after) == []


@pytest.mark.integration
def test_env_refuses_a_comparison_when_no_app_is_installed(migrated_schema):
    if discover_plugins():
        pytest.skip("an app is installed in this environment: the comparison is valid here")
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", "db=test", "check"],
        cwd=ALEMBIC_DIR, env=alembic_env(), capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode != 0
    assert "no app is installed" in proc.stdout + proc.stderr
