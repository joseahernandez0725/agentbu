"""Profile rule data and owner language, post texts, edit language (industry rule data).

* ``business_profiles.rule_data`` (JSONB object, default ``{}``) and ``owner_language`` (default ``en``,
  two lowercase letters).
* ``content_posts.texts``: a JSONB **array** of ``{"language", "text"}`` in the pack's language order (JSONB
  objects do not keep key order and the Caption depends on it). Backfilled from ``post_text`` as English,
  because every existing post is a single-language professional-services post. ``post_text`` stays and
  always equals the first language's text.
* ``owner_edits.language`` (default ``en``).

The downgrade drops the columns and fails loudly when any post has more than one text, because that data
would be lost.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-13
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "business_profiles",
        sa.Column("rule_data", postgresql.JSONB(), server_default="{}", nullable=False),
    )
    op.add_column(
        "business_profiles",
        sa.Column("owner_language", sa.String(length=8), server_default="en", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_business_profiles_owner_language_format"),
        "business_profiles",
        "owner_language ~ '^[a-z]{2}$'",
    )
    op.add_column(
        "content_posts",
        sa.Column("texts", postgresql.JSONB(), server_default="[]", nullable=False),
    )
    op.execute(
        "UPDATE content_posts SET texts = jsonb_build_array("
        "jsonb_build_object('language', 'en', 'text', post_text))"
    )
    op.add_column(
        "owner_edits",
        sa.Column("language", sa.String(length=8), server_default="en", nullable=False),
    )


def downgrade() -> None:
    bind = op.get_bind()
    multi = bind.execute(
        sa.text("SELECT count(*) FROM content_posts WHERE jsonb_array_length(texts) > 1")
    ).scalar_one()
    if multi:
        raise RuntimeError(
            f"cannot downgrade: {multi} post(s) have more than one language text; the extra texts would be lost"
        )
    op.drop_column("owner_edits", "language")
    op.drop_column("content_posts", "texts")
    op.drop_constraint(
        op.f("ck_business_profiles_owner_language_format"), "business_profiles", type_="check"
    )
    op.drop_column("business_profiles", "owner_language")
    op.drop_column("business_profiles", "rule_data")
