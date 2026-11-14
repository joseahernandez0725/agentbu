"""Capture origin, verified flag, API tokens, rate events, profile time zone.

* ``captures``: ``source_url``, ``source_title``, ``origin_app``, ``captured_at``,
  ``sources`` (JSONB list of ``{url, title}``) and ``verified``. Existing rows are all
  manual: they get ``captured_at = created_at``, empty origin, ``sources = []`` and
  ``verified = true``.
* ``source_type_manual`` is replaced by ``source_type_valid`` (manual, mcp, extension);
  a URL scheme CHECK is added as defense in depth.
* ``api_tokens`` (hash only, label CHECK) and ``rate_events`` (sliding-hour counters).
* ``business_profiles.timezone`` (default ``America/Los_Angeles``).

The downgrade restores ``source_type_manual``; it fails loudly if non-manual captures
exist, which is the safe behavior.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-08
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # captures: origin
    op.add_column("captures", sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE captures SET captured_at = created_at")
    op.alter_column(
        "captures",
        "captured_at",
        nullable=False,
        server_default=sa.func.now(),
        existing_type=sa.DateTime(timezone=True),
    )
    op.add_column("captures", sa.Column("source_url", sa.Text(), server_default="", nullable=False))
    op.add_column("captures", sa.Column("source_title", sa.Text(), server_default="", nullable=False))
    op.add_column("captures", sa.Column("origin_app", sa.String(), server_default="", nullable=False))
    op.add_column(
        "captures",
        sa.Column("sources", postgresql.JSONB(), server_default="[]", nullable=False),
    )
    op.add_column(
        "captures",
        sa.Column("verified", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.drop_constraint(op.f("ck_captures_source_type_manual"), "captures", type_="check")
    op.create_check_constraint(
        op.f("ck_captures_source_type_valid"),
        "captures",
        "source_type IN ('manual','mcp','extension')",
    )
    op.create_check_constraint(
        op.f("ck_captures_source_url_http"),
        "captures",
        "source_url = '' OR source_url ~ '^https?://'",
    )

    # profile time zone
    op.add_column(
        "business_profiles",
        sa.Column(
            "timezone", sa.String(), server_default="America/Los_Angeles", nullable=False
        ),
    )

    # tokens
    op.create_table(
        "api_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("label IN ('mcp','extension','pwa')", name=op.f("ck_api_tokens_label_valid")),
    )
    op.create_index(op.f("ix_api_tokens_business_id"), "api_tokens", ["business_id"])

    op.create_table(
        "rate_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "token_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("api_tokens.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("kind IN ('capture','generation')", name=op.f("ck_rate_events_kind_valid")),
    )
    op.create_index(
        "ix_rate_events_token_kind_created", "rate_events", ["token_id", "kind", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_rate_events_token_kind_created", table_name="rate_events")
    op.drop_table("rate_events")
    op.drop_index(op.f("ix_api_tokens_business_id"), table_name="api_tokens")
    op.drop_table("api_tokens")
    op.drop_column("business_profiles", "timezone")
    op.drop_constraint(op.f("ck_captures_source_url_http"), "captures", type_="check")
    op.drop_constraint(op.f("ck_captures_source_type_valid"), "captures", type_="check")
    # Fails if mcp/extension captures exist: the constraint cannot be restored over them.
    op.create_check_constraint(
        op.f("ck_captures_source_type_manual"), "captures", "source_type = 'manual'"
    )
    for column in ("verified", "sources", "origin_app", "source_title", "source_url", "captured_at"):
        op.drop_column("captures", column)
