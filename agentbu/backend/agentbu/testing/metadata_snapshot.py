"""Snapshots of the schema, as plain JSON-able dictionaries, so a test can say "this is exactly what it was".

Two readers, one format per reader:

* :func:`snapshot_metadata` reads the SQLAlchemy ``MetaData`` (what the models declare).
* :func:`snapshot_database` reads a live database through the inspector (what the migrations created).

Each reads tables, columns (type, nullability, server default), the primary key, unique and check constraints (names and texts),
foreign keys (with ``ondelete``) and indexes. ``alembic_version`` is left out. The lean-base spec saved both snapshots before the
move (``tests/data/metadata_baseline.json`` and ``tests/data/database_baseline.json``); a test compares the current state to them.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import CheckConstraint, ForeignKeyConstraint, MetaData, PrimaryKeyConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import Connection
from sqlalchemy.engine.reflection import Inspector

IGNORED_TABLES = frozenset({"alembic_version"})
_DIALECT = postgresql.dialect()


def _type(column_type: Any) -> str:
    return str(column_type.compile(dialect=_DIALECT))


def _default_text(server_default: Any) -> str | None:
    if server_default is None:
        return None
    arg = getattr(server_default, "arg", server_default)
    return str(getattr(arg, "text", arg))


def snapshot_metadata(metadata: MetaData) -> dict[str, Any]:
    """What the models declare, per table."""
    tables: dict[str, Any] = {}
    for name, table in sorted(metadata.tables.items()):
        if name in IGNORED_TABLES:
            continue
        checks, uniques, fks = [], [], []
        for constraint in table.constraints:
            if isinstance(constraint, CheckConstraint):
                checks.append({"name": str(constraint.name), "text": str(constraint.sqltext)})
            elif isinstance(constraint, UniqueConstraint):
                uniques.append({"name": str(constraint.name), "columns": [c.name for c in constraint.columns]})
            elif isinstance(constraint, ForeignKeyConstraint):
                fks.append(
                    {
                        "name": str(constraint.name),
                        "columns": [c.name for c in constraint.columns],
                        "referred_table": constraint.referred_table.name,
                        "referred_columns": [e.column.name for e in constraint.elements],
                        "ondelete": constraint.ondelete,
                    }
                )
            elif not isinstance(constraint, PrimaryKeyConstraint):
                raise TypeError(f"unexpected constraint {type(constraint).__name__} on {name}")
        tables[name] = {
            "columns": [
                {
                    "name": column.name,
                    "type": _type(column.type),
                    "nullable": bool(column.nullable),
                    "server_default": _default_text(column.server_default),
                }
                for column in table.columns
            ],
            "primary_key": [c.name for c in table.primary_key.columns],
            "checks": sorted(checks, key=lambda c: c["name"]),
            "uniques": sorted(uniques, key=lambda c: c["name"]),
            "foreign_keys": sorted(fks, key=lambda c: c["name"]),
            "indexes": sorted(
                ({"name": str(i.name), "columns": [c.name for c in i.columns], "unique": bool(i.unique)} for i in table.indexes),
                key=lambda i: i["name"],
            ),
        }
    return {"tables": tables}


def snapshot_inspector(inspector: Inspector) -> dict[str, Any]:
    """What a database holds, per table, read through an inspector."""
    tables: dict[str, Any] = {}
    for name in sorted(inspector.get_table_names()):
        if name in IGNORED_TABLES:
            continue
        pk = inspector.get_pk_constraint(name)
        tables[name] = {
            "columns": [
                {
                    "name": c["name"],
                    "type": _type(c["type"]),
                    "nullable": bool(c["nullable"]),
                    "server_default": None if c.get("default") is None else str(c["default"]),
                }
                for c in inspector.get_columns(name)
            ],
            "primary_key": list(pk.get("constrained_columns") or []),
            "primary_key_name": pk.get("name"),
            "checks": sorted(
                ({"name": str(c["name"]), "text": str(c["sqltext"])} for c in inspector.get_check_constraints(name)),
                key=lambda c: c["name"],
            ),
            "uniques": sorted(
                ({"name": str(u["name"]), "columns": list(u["column_names"])} for u in inspector.get_unique_constraints(name)),
                key=lambda u: u["name"],
            ),
            "foreign_keys": sorted(
                (
                    {
                        "name": str(f["name"]),
                        "columns": list(f["constrained_columns"]),
                        "referred_table": f["referred_table"],
                        "referred_columns": list(f["referred_columns"]),
                        "ondelete": (f.get("options") or {}).get("ondelete"),
                    }
                    for f in inspector.get_foreign_keys(name)
                ),
                key=lambda f: f["name"],
            ),
            "indexes": sorted(
                (
                    {"name": str(i["name"]), "columns": list(i["column_names"]), "unique": bool(i["unique"])}
                    for i in inspector.get_indexes(name)
                ),
                key=lambda i: i["name"],
            ),
        }
    return {"tables": tables}


def snapshot_database(connection: Connection) -> dict[str, Any]:
    """Like :func:`snapshot_inspector`, for a synchronous connection (use ``connection.run_sync`` from async code)."""
    from sqlalchemy import inspect

    return snapshot_inspector(inspect(connection))


def differences(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """Plain sentences naming each difference between two snapshots; empty when they are equal."""
    found: list[str] = []
    exp, act = expected["tables"], actual["tables"]
    for name in sorted(set(exp) - set(act)):
        found.append(f"table {name}: missing")
    for name in sorted(set(act) - set(exp)):
        found.append(f"table {name}: not in the baseline")
    for name in sorted(set(exp) & set(act)):
        for part in sorted(set(exp[name]) | set(act[name])):
            if exp[name].get(part) != act[name].get(part):
                found.append(f"table {name}: {part} differs: baseline {exp[name].get(part)!r}, now {act[name].get(part)!r}")
    return found
