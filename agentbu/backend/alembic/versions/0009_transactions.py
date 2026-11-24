"""The business's transactions (business-data, task 8, minimal version).

* ``transactions``: one row per bank row the owner chose to send, replace-not-add by ``(business_id, row_key)``. It holds the date, the
  direction, the share that counts for the business as a signed integer number of cents, and the cleaned description. It holds no
  original amount, no percentage, no category, no label and no raw text.

Additive and compatible with ``0008``: no existing table or column changes. The downgrade drops only what this revision created.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-23
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "business_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("row_key", sa.String(length=64), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("direction", sa.String(length=3), nullable=False),
        sa.Column("share_cents", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "row_key", name=op.f("uq_transactions_business_id")),
        sa.CheckConstraint("direction IN ('in','out')", name=op.f("ck_transactions_direction_valid")),
    )
    op.create_index(op.f("ix_transactions_business_id"), "transactions", ["business_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_transactions_business_id"), table_name="transactions")
    op.drop_table("transactions")
