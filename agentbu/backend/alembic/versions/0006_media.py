"""Photo captures (construction task 3.1).

* ``captures.media_type`` (``''`` or ``'photo'``), ``owner_note`` and ``photo_description``.
* ``capture_photos``: the sanitized JPEG bytes of a photo capture, one row per capture, removed with it
  (``ON DELETE CASCADE``). Cloud Run has no persistent disk, so photos live in PostgreSQL.
* ``content_posts.photo_capture_id``: the photo of a post, fixed at generation.

The downgrade fails loudly when a photo capture exists, because the photo would be lost.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-14
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("captures", sa.Column("media_type", sa.String(), server_default="", nullable=False))
    op.add_column("captures", sa.Column("owner_note", sa.Text(), server_default="", nullable=False))
    op.add_column("captures", sa.Column("photo_description", sa.Text(), server_default="", nullable=False))
    op.create_check_constraint(
        op.f("ck_captures_media_type_valid"), "captures", "media_type IN ('','photo')"
    )
    op.create_table(
        "capture_photos",
        sa.Column("capture_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["capture_id"],
            ["captures.id"],
            name=op.f("fk_capture_photos_capture_id_captures"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("capture_id", name=op.f("pk_capture_photos")),
    )
    op.add_column(
        "content_posts", sa.Column("photo_capture_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_content_posts_photo_capture_id_captures"),
        "content_posts",
        "captures",
        ["photo_capture_id"],
        ["id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    used = bind.execute(sa.text("SELECT count(*) FROM captures WHERE media_type <> ''")).scalar_one()
    if used:
        raise RuntimeError(f"cannot downgrade: {used} photo capture(s) exist; the photos would be lost")
    op.drop_constraint(
        op.f("fk_content_posts_photo_capture_id_captures"), "content_posts", type_="foreignkey"
    )
    op.drop_column("content_posts", "photo_capture_id")
    op.drop_table("capture_photos")
    op.drop_constraint(op.f("ck_captures_media_type_valid"), "captures", type_="check")
    op.drop_column("captures", "photo_description")
    op.drop_column("captures", "owner_note")
    op.drop_column("captures", "media_type")
