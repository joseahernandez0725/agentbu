"""Unit tests for ContentBu's model metadata and constraints (no database required).

Moved from the base's ``tests/test_models.py`` with the models (lean-base spec); the assertions are the same.
"""

from __future__ import annotations

from sqlalchemy import CheckConstraint
from sqlalchemy.dialects.postgresql import UUID

from agentbu.models import Base

APP_TABLES = {"ideas", "idea_captures", "content_posts", "claims", "advisory_flags", "owner_edits"}
BUSINESS_SCOPED = {"ideas", "content_posts", "owner_edits"}


def _table(name: str):
    return Base.metadata.tables[name]


def _check_sql(table_name: str) -> list[str]:
    return [str(c.sqltext) for c in _table(table_name).constraints if isinstance(c, CheckConstraint)]


def test_the_app_tables_are_on_the_base_metadata() -> None:
    assert APP_TABLES <= set(Base.metadata.tables)


def test_uuid_primary_keys() -> None:
    for name in APP_TABLES - {"idea_captures"}:
        pk = _table(name).c.id
        assert pk.primary_key and isinstance(pk.type, UUID)


def test_business_id_fks_are_indexed() -> None:
    for name in BUSINESS_SCOPED:
        col = _table(name).c.business_id
        assert col.index or col.unique, name
        assert {fk.column.table.name for fk in col.foreign_keys} == {"businesses"}


def test_check_constraints() -> None:
    assert "'new','used','rejected'" in _check_sql("ideas")[0]
    assert "'draft','approved','posted'" in _check_sql("content_posts")[0]


def test_claim_source_capture_fk_and_join_table_pk() -> None:
    fks = _table("claims").c.source_capture_id.foreign_keys
    assert {fk.column.table.name for fk in fks} == {"captures"}
    assert {c.name for c in _table("idea_captures").primary_key.columns} == {
        "idea_id",
        "capture_id",
    }
