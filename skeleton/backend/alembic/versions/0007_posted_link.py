"""Posted date and public link of a post (publishing spec).

* ``content_posts.posted_at``: when the owner marked the post posted. Posts already ``posted`` get their ``updated_at``.
* ``content_posts.posted_url``: the public link the owner pasted, validated against the network's domains before it is stored.

Both are nullable. The downgrade drops them (the date is derived from ``updated_at`` on the way up, so only a pasted link is lost).

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-15
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("content_posts", sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("content_posts", sa.Column("posted_url", sa.Text(), nullable=True))
    op.execute("UPDATE content_posts SET posted_at = updated_at WHERE status = 'posted'")


def downgrade() -> None:
    op.drop_column("content_posts", "posted_url")
    op.drop_column("content_posts", "posted_at")
