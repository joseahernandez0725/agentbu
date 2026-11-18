"""The skeleton's own tables: the owner hand-off, public access limits, and the public part of the profile (lean-base spec).

* ``owner_handoffs``: items an app leaves for the owner to see and act on (status ``open``, ``seen``, ``done``).
* ``public_rate_events``: one row per call to a public route, keyed by a keyed hash (never an address), for the sliding-hour
  limits per IP and per business, and for wrong judges' codes.
* ``business_profiles.public_info``: what the owner wrote for the public (``services``, ``hours``, ``areas``), default ``{}``.

Additive and compatible with ``0007``: no existing table or column changes except the one new column, which has a server
default. The downgrade drops only what this revision created. ``0001`` to ``0007`` created tables that were born before the skeleton
was extracted; they are history and stay as they are.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-19
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "business_profiles",
        sa.Column("public_info", postgresql.JSONB(), server_default="{}", nullable=False),
    )

    op.create_table(
        "owner_handoffs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("app", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default="open", nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("details", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('open','seen','done')", name=op.f("ck_owner_handoffs_status_valid")),
    )
    op.create_index(op.f("ix_owner_handoffs_business_id"), "owner_handoffs", ["business_id"])
    op.create_index(
        "ix_owner_handoffs_business_status_created", "owner_handoffs", ["business_id", "status", "created_at"]
    )

    op.create_table(
        "public_rate_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("scope IN ('ip','business','code_guess')", name=op.f("ck_public_rate_events_scope_valid")),
    )
    op.create_index(
        "ix_public_rate_events_scope_key_created", "public_rate_events", ["scope", "key_hash", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_public_rate_events_scope_key_created", table_name="public_rate_events")
    op.drop_table("public_rate_events")
    op.drop_index("ix_owner_handoffs_business_status_created", table_name="owner_handoffs")
    op.drop_index(op.f("ix_owner_handoffs_business_id"), table_name="owner_handoffs")
    op.drop_table("owner_handoffs")
    op.drop_column("business_profiles", "public_info")
