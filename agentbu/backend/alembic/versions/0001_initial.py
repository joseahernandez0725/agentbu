"""Initial schema: all skeleton-core tables, indexes and CHECK constraints.

Revision ID: 0001
Revises:
Create Date: 2026-11-08
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid_pk() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False)


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )


def _updated_at() -> sa.Column:
    return sa.Column(
        "updated_at",
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )


def _business_id() -> sa.Column:
    return sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=False)


def _business_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["business_id"],
        ["businesses.id"],
        name=op.f(f"fk_{table}_business_id_businesses"),
        ondelete="CASCADE",
    )


def upgrade() -> None:
    op.create_table(
        "businesses",
        _uuid_pk(),
        sa.Column("style_pack", sa.String(), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_businesses")),
    )

    op.create_table(
        "business_profiles",
        _uuid_pk(),
        _business_id(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("audience", postgresql.JSONB(), nullable=False),
        sa.Column("topics", postgresql.JSONB(), nullable=False),
        sa.Column("trusted_sources", postgresql.JSONB(), nullable=False),
        sa.Column("voice_samples", postgresql.JSONB(), nullable=False),
        sa.Column("hard_rules", postgresql.JSONB(), nullable=False),
        _created_at(),
        _updated_at(),
        _business_fk("business_profiles"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_profiles")),
        sa.UniqueConstraint(
            "business_id", name=op.f("uq_business_profiles_business_id")
        ),
    )
    op.create_index(
        op.f("ix_business_profiles_business_id"),
        "business_profiles",
        ["business_id"],
    )

    op.create_table(
        "discarded_counters",
        _uuid_pk(),
        _business_id(),
        sa.Column("count", sa.Integer(), server_default="0", nullable=False),
        _business_fk("discarded_counters"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discarded_counters")),
        sa.UniqueConstraint(
            "business_id", name=op.f("uq_discarded_counters_business_id")
        ),
    )
    op.create_index(
        op.f("ix_discarded_counters_business_id"),
        "discarded_counters",
        ["business_id"],
    )

    op.create_table(
        "captures",
        _uuid_pk(),
        _business_id(),
        sa.Column("source_type", sa.String(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("classification", sa.String(), nullable=False),
        _created_at(),
        sa.CheckConstraint(
            "source_type = 'manual'", name=op.f("ck_captures_source_type_manual")
        ),
        sa.CheckConstraint(
            "classification = 'business_relevant'",
            name=op.f("ck_captures_classification_business_relevant"),
        ),
        _business_fk("captures"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_captures")),
    )
    op.create_index(op.f("ix_captures_business_id"), "captures", ["business_id"])

    op.create_table(
        "ideas",
        _uuid_pk(),
        _business_id(),
        sa.Column("status", sa.String(), server_default="new", nullable=False),
        sa.Column("concept", sa.Text(), nullable=False),
        _created_at(),
        _updated_at(),
        sa.CheckConstraint(
            "status IN ('new','used','rejected')", name=op.f("ck_ideas_status_valid")
        ),
        _business_fk("ideas"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ideas")),
    )
    op.create_index(op.f("ix_ideas_business_id"), "ideas", ["business_id"])

    op.create_table(
        "idea_captures",
        sa.Column("idea_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("capture_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["idea_id"],
            ["ideas.id"],
            name=op.f("fk_idea_captures_idea_id_ideas"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["capture_id"],
            ["captures.id"],
            name=op.f("fk_idea_captures_capture_id_captures"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("idea_id", "capture_id", name=op.f("pk_idea_captures")),
    )

    op.create_table(
        "content_posts",
        _uuid_pk(),
        _business_id(),
        sa.Column("idea_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("post_text", sa.Text(), nullable=False),
        sa.Column("network", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default="draft", nullable=False),
        sa.Column("deterministic_compliant", sa.Boolean(), nullable=False),
        sa.Column("non_compliance_reason", sa.Text(), nullable=True),
        _created_at(),
        _updated_at(),
        sa.CheckConstraint(
            "status IN ('draft','approved','posted')",
            name=op.f("ck_content_posts_status_valid"),
        ),
        _business_fk("content_posts"),
        sa.ForeignKeyConstraint(
            ["idea_id"], ["ideas.id"], name=op.f("fk_content_posts_idea_id_ideas")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_posts")),
    )
    op.create_index(
        op.f("ix_content_posts_business_id"), "content_posts", ["business_id"]
    )
    op.create_index(op.f("ix_content_posts_idea_id"), "content_posts", ["idea_id"])

    op.create_table(
        "claims",
        _uuid_pk(),
        sa.Column("content_post_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source_capture_id", postgresql.UUID(as_uuid=True), nullable=False),
        _created_at(),
        sa.ForeignKeyConstraint(
            ["content_post_id"],
            ["content_posts.id"],
            name=op.f("fk_claims_content_post_id_content_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_capture_id"],
            ["captures.id"],
            name=op.f("fk_claims_source_capture_id_captures"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_claims")),
    )
    op.create_index(op.f("ix_claims_content_post_id"), "claims", ["content_post_id"])
    op.create_index(
        op.f("ix_claims_source_capture_id"), "claims", ["source_capture_id"]
    )

    op.create_table(
        "advisory_flags",
        _uuid_pk(),
        sa.Column("content_post_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        _created_at(),
        sa.ForeignKeyConstraint(
            ["content_post_id"],
            ["content_posts.id"],
            name=op.f("fk_advisory_flags_content_post_id_content_posts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_advisory_flags")),
    )
    op.create_index(
        op.f("ix_advisory_flags_content_post_id"),
        "advisory_flags",
        ["content_post_id"],
    )

    op.create_table(
        "owner_edits",
        _uuid_pk(),
        _business_id(),
        sa.Column("content_post_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_text", sa.Text(), nullable=False),
        sa.Column("new_text", sa.Text(), nullable=False),
        _created_at(),
        _business_fk("owner_edits"),
        sa.ForeignKeyConstraint(
            ["content_post_id"],
            ["content_posts.id"],
            name=op.f("fk_owner_edits_content_post_id_content_posts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_owner_edits")),
    )
    op.create_index(op.f("ix_owner_edits_business_id"), "owner_edits", ["business_id"])
    op.create_index(
        op.f("ix_owner_edits_content_post_id"), "owner_edits", ["content_post_id"]
    )

    op.create_table(
        "nebius_call_logs",
        _uuid_pk(),
        _business_id(),
        sa.Column("model_id", sa.String(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost", sa.Numeric(12, 8), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("purpose", sa.String(), nullable=False),
        _created_at(),
        _business_fk("nebius_call_logs"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_nebius_call_logs")),
    )
    op.create_index(
        op.f("ix_nebius_call_logs_business_id"), "nebius_call_logs", ["business_id"]
    )


def downgrade() -> None:
    # Reverse dependency order; dropping a table drops its indexes/constraints.
    op.drop_table("nebius_call_logs")
    op.drop_table("owner_edits")
    op.drop_table("advisory_flags")
    op.drop_table("claims")
    op.drop_table("content_posts")
    op.drop_table("idea_captures")
    op.drop_table("ideas")
    op.drop_table("captures")
    op.drop_table("discarded_counters")
    op.drop_table("business_profiles")
    op.drop_table("businesses")
