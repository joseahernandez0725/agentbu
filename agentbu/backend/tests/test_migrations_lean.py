"""Migrations of the lean base: the first seven revisions are history, 0008 is additive, and the database matches the models.

* ``0001`` to ``0007`` are unchanged (their SHA-256, with line endings normalized, equals the one recorded in
  ``docs/lean-base-baseline.md`` before the work began) and form one linear chain.
* ``0008`` only adds: no drop, rename or stamp in its upgrade, and its downgrade drops exactly what its upgrade created.
* On a database upgraded to the head, what the inspector sees is what the models say (the check ``alembic check`` makes).
"""
from __future__ import annotations

import ast
import hashlib
import re
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from agentbu.models import Base
from agentbu.testing.fixtures import ALEMBIC_DIR

VERSIONS = ALEMBIC_DIR / "alembic" / "versions"

# SHA-256 of each file with CRLF turned into LF, recorded on 19 Nov 2026 before the lean-base work (docs/lean-base-baseline.md).
RECORDED = {
    "0001": "4f3162f28666c5bddfedf3926e55e03c84e293d8f7fa1b1ed6facb84bf3e5ec8",
    "0002": "346bcebe3da15223da5011837236a981daeef85a102de87cf342aa4f61f8b40f",
    "0003": "c19deffbbb454d22aa2a8ea6e92c1c9cd4c59924ea67b72526ba59fb9f10ba08",
    "0004": "51ca4ab1886282d82fadd59fef3991d40f7d842d2befb5407b51aa9e11e3f982",
    "0005": "a076eba2358acbd747b2b3e9d5dc05d5ce40815d232791f9e9811e8751a0800c",
    "0006": "30641ada47c2c088b999f4d4cb0f789bbb6e4df67b945e8a98441c47ea667247",
    "0007": "ac1df94cb7d60a372cd144fe4ea24c90c6346d07a100d318fc0c6008ac97d1e0",
}
NEW_TABLES = {"owner_handoffs", "public_rate_events"}


def _revision_file(number: str) -> Path:
    (path,) = VERSIONS.glob(f"{number}_*.py")
    return path


def test_the_applied_migrations_are_unchanged():
    for number, expected in RECORDED.items():
        digest = hashlib.sha256(_revision_file(number).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        assert digest == expected, f"{number} was edited: applied migrations are history and are never rewritten"


def test_the_chain_is_linear_from_0001_and_0009_is_the_head():
    # Changed on purpose (business-data, task 8): the head is 0009, which adds `transactions` after 0008.
    script = ScriptDirectory.from_config(Config(str(ALEMBIC_DIR / "alembic.ini")))
    assert script.get_heads() == ["0009"]
    chain = [rev.revision for rev in script.walk_revisions()]
    assert chain == ["0009", "0008", "0007", "0006", "0005", "0004", "0003", "0002", "0001"]
    assert script.get_revision("0008").down_revision == "0007"
    assert script.get_revision("0009").down_revision == "0008"
    assert all(script.get_revision(n).branch_labels == set() for n in RECORDED)


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)


def _calls(node: ast.AST) -> list[tuple[str, tuple[str, ...]]]:
    """(operation, string arguments) of every ``op.<operation>(...)`` call under ``node``."""
    found = []
    for call in ast.walk(node):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.value.id == "op":
            strings = tuple(a.value for a in call.args if isinstance(a, ast.Constant) and isinstance(a.value, str))
            found.append((call.func.attr, strings))
    return found


def test_0008_only_adds_and_its_downgrade_drops_exactly_what_it_created():
    source = _revision_file("0008").read_text(encoding="utf-8")
    tree = ast.parse(source)
    up, down = _calls(_function(tree, "upgrade")), _calls(_function(tree, "downgrade"))

    forbidden = {"drop_table", "drop_column", "drop_index", "drop_constraint", "alter_column", "rename_table", "execute"}
    assert not [name for name, _ in up if name in forbidden], "0008 must not change or remove anything that exists"
    assert not re.search(r"\b(stamp|rename)", source.lower())

    created_tables = {args[0] for name, args in up if name == "create_table"}
    assert created_tables == NEW_TABLES
    dropped_tables = {args[0] for name, args in down if name == "drop_table"}
    assert dropped_tables == created_tables
    added_columns = [(n, a) for n, a in up if n == "add_column"]
    dropped_columns = [(n, a) for n, a in down if n == "drop_column"]
    assert [a[0] for _, a in added_columns] == ["business_profiles"] and [a[0] for _, a in dropped_columns] == ["business_profiles"]


def test_0009_only_adds_the_transactions_table_and_its_downgrade_drops_exactly_that():
    source = _revision_file("0009").read_text(encoding="utf-8")
    tree = ast.parse(source)
    up, down = _calls(_function(tree, "upgrade")), _calls(_function(tree, "downgrade"))
    forbidden = {"drop_table", "drop_column", "drop_index", "drop_constraint", "alter_column", "rename_table", "add_column", "execute"}
    assert not [name for name, _ in up if name in forbidden], "0009 must not change or remove anything that exists"
    assert not re.search(r"\b(stamp|rename)", source.lower())
    assert {args[0] for name, args in up if name == "create_table"} == {"transactions"}
    assert {args[0] for name, args in down if name == "drop_table"} == {"transactions"}
    # No original amount, percentage, category, label or raw text column.
    for forbidden_word in ("category", "percent", "original", "label", "raw", "float", "Numeric"):
        assert forbidden_word not in source.split("def upgrade")[1].split("def downgrade")[0]
@pytest.mark.integration
async def test_empty_upgrade_matches_baseline(engine):
    """``upgrade head`` on an empty test database creates exactly what it created before the lean-base move.

    ``tests/data/database_baseline.json`` was read through the inspector on 19 Nov 2026, before anything moved (tables, columns with
    type, nullability and server default, primary keys, checks, uniques, foreign keys with ``ondelete``, indexes). The migrations,
    not the models, build this database, so the comparison holds whichever apps are installed.
    """
    import json

    from agentbu.testing.metadata_snapshot import differences, snapshot_database

    baseline = json.loads((Path(__file__).parent / "data" / "database_baseline.json").read_text(encoding="utf-8"))
    async with engine.connect() as connection:
        now = await connection.run_sync(snapshot_database)
    assert differences(baseline, json.loads(json.dumps(now))) == []


@pytest.mark.integration
async def test_the_database_at_the_head_matches_the_models_and_has_the_new_tables(engine):
    """What ``alembic check`` makes, for the models this environment has.

    Installed apps are loaded first (as ``env.py`` does). A table of the chain that no installed code declares (an app's table,
    born before the skeleton, in an environment without that app) is not this environment's to judge: its ``remove_table`` is
    set aside, and that app's suite checks it. Every other difference fails.
    """
    from agentbu.plugin import discover_plugins

    discover_plugins()

    def inspect_and_compare(sync_connection):
        inspector = inspect(sync_connection)
        context = MigrationContext.configure(sync_connection, opts={"compare_type": True, "compare_server_default": True})
        return set(inspector.get_table_names()), compare_metadata(context, Base.metadata), inspector.get_columns("business_profiles")

    async with engine.connect() as connection:
        tables, diff, profile_columns = await connection.run_sync(inspect_and_compare)
    assert NEW_TABLES | {"transactions"} <= tables
    undeclared_tables = {
        d[1].name for d in diff if isinstance(d, tuple) and d[0] == "remove_table" and d[1].name not in Base.metadata.tables
    }

    def set_aside(d) -> bool:  # the table itself, or one of its indexes
        if not isinstance(d, tuple):
            return False
        if d[0] == "remove_table":
            return d[1].name in undeclared_tables
        return d[0] == "remove_index" and d[1].table.name in undeclared_tables

    rest = [d for d in diff if not set_aside(d)]
    assert rest == [], f"the models and the migrations disagree (what `alembic check` would report): {rest}"
    # Only tables that existed before the lean-base move may be set aside (read from the database baseline, not named here).
    import json

    born_before = set(json.loads((Path(__file__).parent / "data" / "database_baseline.json").read_text(encoding="utf-8"))["tables"])
    assert undeclared_tables <= born_before - set(Base.metadata.tables)
    public_info = next(c for c in profile_columns if c["name"] == "public_info")
    assert public_info["nullable"] is False and "{}" in str(public_info["default"])
