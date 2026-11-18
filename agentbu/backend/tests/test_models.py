"""Unit tests for ORM model metadata and constraints (no database required)."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.schema import CreateTable

from agentbu.models import Base

EXPECTED_TABLES = {
    "businesses",
    "business_profiles",
    "discarded_counters",
    "captures",
    "ideas",
    "idea_captures",
    "content_posts",
    "claims",
    "advisory_flags",
    "owner_edits",
    "nebius_call_logs",
    "api_tokens",
    "rate_events",
    "capture_photos",
    "owner_handoffs",
    "public_rate_events",
}
BUSINESS_SCOPED = {
    "owner_handoffs",
    "business_profiles",
    "discarded_counters",
    "captures",
    "ideas",
    "content_posts",
    "owner_edits",
    "nebius_call_logs",
    "api_tokens",
}


def _table(name: str):
    return Base.metadata.tables[name]


def _check_sql(table_name: str) -> list[str]:
    return [
        str(c.sqltext)
        for c in _table(table_name).constraints
        if isinstance(c, CheckConstraint)
    ]


def test_metadata_contains_all_tables() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_uuid_primary_keys_and_jsonb_columns() -> None:
    for name in EXPECTED_TABLES - {"idea_captures", "rate_events", "capture_photos", "public_rate_events"}:
        pk = _table(name).c.id
        assert pk.primary_key and isinstance(pk.type, UUID)
    profile = _table("business_profiles")
    for col in ("audience", "topics", "trusted_sources", "voice_samples", "hard_rules"):
        assert isinstance(profile.c[col].type, JSONB)


def test_business_id_fks_are_indexed() -> None:
    for name in BUSINESS_SCOPED:
        col = _table(name).c.business_id
        assert col.index or col.unique, name
        assert {fk.column.table.name for fk in col.foreign_keys} == {"businesses"}


def test_unique_business_id_on_one_to_one_tables() -> None:
    for name in ("business_profiles", "discarded_counters"):
        uniques = [
            tuple(c.name for c in u.columns)
            for u in _table(name).constraints
            if isinstance(u, UniqueConstraint)
        ]
        assert ("business_id",) in uniques, name


def test_check_constraints() -> None:
    captures = " ".join(_check_sql("captures"))
    assert "classification = 'business_relevant'" in captures
    assert "source_type IN ('manual','mcp','extension')" in captures
    assert "source_url ~ '^https?://'" in captures
    assert "label IN ('mcp','extension','pwa')" in " ".join(_check_sql("api_tokens"))
    assert "'new','used','rejected'" in _check_sql("ideas")[0]
    assert "'draft','approved','posted'" in _check_sql("content_posts")[0]


def test_business_style_pack_not_null_and_counter_default() -> None:
    assert _table("businesses").c.style_pack.nullable is False
    assert _table("discarded_counters").c.count.default.arg == 0


def test_claim_source_capture_fk_and_join_table_pk() -> None:
    fks = _table("claims").c.source_capture_id.foreign_keys
    assert {fk.column.table.name for fk in fks} == {"captures"}
    assert {c.name for c in _table("idea_captures").primary_key.columns} == {
        "idea_id",
        "capture_id",
    }


def test_create_table_compiles_for_postgresql() -> None:
    dialect = postgresql.dialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert f"CREATE TABLE {table.name}" in ddl
    captures = str(CreateTable(_table("captures")).compile(dialect=dialect))
    assert "CHECK (classification = 'business_relevant')" in captures


def test_capture_photos_is_keyed_by_its_capture_and_removed_with_it() -> None:
    table = _table("capture_photos")
    (pk,) = table.primary_key.columns
    assert pk.name == "capture_id"
    (fk,) = pk.foreign_keys
    assert fk.column.table.name == "captures" and fk.ondelete == "CASCADE"
