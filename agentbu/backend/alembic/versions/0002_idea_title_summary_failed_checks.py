"""Idea title + summary, and structured failed checks on posts.

* ``ideas.concept`` becomes ``ideas.title`` (``VARCHAR(80)``). Existing values are
  truncated to 80 characters; the old text had title and summary joined, and there is
  no reliable way to split it, so ``summary`` starts empty for existing rows.
* ``ideas.summary`` (``TEXT``, default empty) holds the separate longer explanation.
* ``content_posts.failed_checks`` (``JSONB``, default ``[]``) stores the failed
  deterministic checks in structured form: ``[{"check", "reason", "data"}]``.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-08
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "ideas",
        "concept",
        new_column_name="title",
        type_=sa.String(length=80),
        existing_type=sa.Text(),
        existing_nullable=False,
        postgresql_using="left(concept, 80)",
    )
    op.add_column(
        "ideas",
        sa.Column("summary", sa.Text(), server_default="", nullable=False),
    )
    op.add_column(
        "content_posts",
        sa.Column(
            "failed_checks",
            postgresql.JSONB(),
            server_default="[]",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("content_posts", "failed_checks")
    op.drop_column("ideas", "summary")
    op.alter_column(
        "ideas",
        "title",
        new_column_name="concept",
        type_=sa.Text(),
        existing_type=sa.String(length=80),
        existing_nullable=False,
    )
