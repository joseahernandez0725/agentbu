"""Business facts and default post languages (owner decisions before construction task 3).

* ``business_profiles.business_facts`` (JSONB object, default ``{}``): the business's public contact facts
  (``phone``, ``website``, ``email``; only those set). No street address.
* ``business_profiles.default_languages`` (JSONB array, default ``[]``): the languages a new post is written in
  unless the request names others, in order. Empty means every language the style pack supports, so every
  existing profile keeps the behavior it had.

A post needs no new column: it keeps the languages it was generated with in ``content_posts.texts`` (0004).

The downgrade drops both columns and fails loudly when any profile holds data in them, because that data would
be lost.

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-14
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "business_profiles",
        sa.Column("business_facts", postgresql.JSONB(), server_default="{}", nullable=False),
    )
    op.add_column(
        "business_profiles",
        sa.Column("default_languages", postgresql.JSONB(), server_default="[]", nullable=False),
    )


def downgrade() -> None:
    bind = op.get_bind()
    used = bind.execute(
        sa.text(
            "SELECT count(*) FROM business_profiles "
            "WHERE business_facts <> '{}'::jsonb OR default_languages <> '[]'::jsonb"
        )
    ).scalar_one()
    if used:
        raise RuntimeError(
            f"cannot downgrade: {used} profile(s) hold business facts or default languages; that data would be lost"
        )
    op.drop_column("business_profiles", "default_languages")
    op.drop_column("business_profiles", "business_facts")
