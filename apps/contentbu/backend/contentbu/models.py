"""ContentBu's models: ideas, posts with their claims and advisory flags, and owner edits.

They are declared on the base's ``Base`` (same metadata, same naming convention) with the base's column helpers, so their
tables, columns, constraints and indexes are exactly the ones revisions ``0001`` to ``0007`` created: those tables were born
before the skeleton and stay in the base's chain. Moved from ``agentbu.models`` by the lean-base spec; the declarations did not
change (``tests/test_lean_move.py`` compares the metadata to a snapshot taken before the move).

``contentbu.plugin`` imports this module, so loading the app registers these tables on the metadata (the app's Alembic
environment and ``alembic check`` see them through ``agentbu/backend/alembic/env.py``, which loads every installed app).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

import agentbu.models as base
from agentbu.models import Base, Capture


class Idea(Base):
    __tablename__ = "ideas"
    __table_args__ = (
        CheckConstraint("status IN ('new','used','rejected')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = base.uuid_pk()
    business_id: Mapped[uuid.UUID] = base.business_fk()
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="new", server_default="new"
    )
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    summary: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    created_at: Mapped[dt.datetime] = base.created_at()
    updated_at: Mapped[dt.datetime] = base.updated_at()

    captures: Mapped[list[Capture]] = relationship(secondary="idea_captures")


class IdeaCapture(Base):
    """Join table: the captures an idea was derived from."""

    __tablename__ = "idea_captures"

    idea_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ideas.id", ondelete="CASCADE"),
        primary_key=True,
    )
    capture_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("captures.id", ondelete="CASCADE"),
        primary_key=True,
    )


class ContentPost(Base):
    __tablename__ = "content_posts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','approved','posted')", name="status_valid"
        ),
    )

    id: Mapped[uuid.UUID] = base.uuid_pk()
    business_id: Mapped[uuid.UUID] = base.business_fk()
    idea_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ideas.id"), nullable=False, index=True
    )
    # Always equals the first language's text, so every older reader keeps working.
    post_text: Mapped[str] = mapped_column(Text, nullable=False)
    # An ARRAY of {"language", "text"} in the pack's language order (JSONB objects do not keep key order).
    texts: Mapped[Any] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    network: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="draft", server_default="draft"
    )
    deterministic_compliant: Mapped[bool] = mapped_column(nullable=False)
    non_compliance_reason: Mapped[str | None] = mapped_column(Text)
    # Structured form of the failed deterministic checks: [{"check", "reason", "data"}].
    failed_checks: Mapped[Any] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    # The photo capture of the post, fixed at generation (None for a text post).
    photo_capture_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("captures.id"), nullable=True
    )
    # When the owner marked the post posted, and the public link they pasted (both None until then).
    posted_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    posted_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = base.created_at()
    updated_at: Mapped[dt.datetime] = base.updated_at()

    claims: Mapped[list[Claim]] = relationship(
        back_populates="content_post", cascade="all, delete-orphan"
    )
    advisory_flags: Mapped[list[AdvisoryFlag]] = relationship(
        back_populates="content_post", cascade="all, delete-orphan"
    )


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[uuid.UUID] = base.uuid_pk()
    content_post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("content_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Backstop for honesty: every stored claim resolves to a real capture.
    source_capture_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("captures.id"), nullable=False, index=True
    )
    created_at: Mapped[dt.datetime] = base.created_at()

    content_post: Mapped[ContentPost] = relationship(back_populates="claims")
    # The cited capture, for the origin shown with each claim. ``raise_on_sql`` makes an
    # unloaded read fail loudly instead of hitting the database in async code; the
    # repository eager-loads it.
    source: Mapped[Capture | None] = relationship(
        "Capture", viewonly=True, lazy="raise_on_sql", foreign_keys=[source_capture_id]
    )


class AdvisoryFlag(Base):
    __tablename__ = "advisory_flags"

    id: Mapped[uuid.UUID] = base.uuid_pk()
    content_post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("content_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[dt.datetime] = base.created_at()

    content_post: Mapped[ContentPost] = relationship(back_populates="advisory_flags")


class OwnerEdit(Base):
    __tablename__ = "owner_edits"

    id: Mapped[uuid.UUID] = base.uuid_pk()
    business_id: Mapped[uuid.UUID] = base.business_fk()
    content_post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("content_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_text: Mapped[str] = mapped_column(Text, nullable=False)
    new_text: Mapped[str] = mapped_column(Text, nullable=False)
    # Language of the edited text.
    language: Mapped[str] = mapped_column(
        String(8), nullable=False, default="en", server_default="en"
    )
    created_at: Mapped[dt.datetime] = base.created_at()


__all__ = ["AdvisoryFlag", "Claim", "ContentPost", "Idea", "IdeaCapture", "OwnerEdit"]
