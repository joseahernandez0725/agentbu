"""SQLAlchemy 2 ORM models.

Typed ``Mapped``/``mapped_column`` declarations with PostgreSQL-native UUID
primary keys and JSONB for structured fields. Every business-scoped table has
an indexed ``business_id`` foreign key. Schema-level CHECK constraints make the
privacy boundary (``captures.classification = 'business_relevant'``) and the
status machines enforceable in the database.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    LargeBinary,
    Boolean,
    CheckConstraint,
    Index,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Deterministic constraint names so Alembic autogenerate stays stable.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base for all models."""

    type_annotation_map = {
        uuid.UUID: UUID(as_uuid=True),
        dt.datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
    }


Base.metadata.naming_convention = NAMING_CONVENTION


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[dt.datetime]:
    return mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


def _updated_at() -> Mapped[dt.datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


def _business_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def _jsonb_default(kind: type) -> Mapped[Any]:
    return mapped_column(JSONB, nullable=False, default=kind)


class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Industry slug, e.g. "professional-services" or "restaurant".
    style_pack: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[dt.datetime] = _created_at()

    profile: Mapped[BusinessProfile | None] = relationship(
        back_populates="business", uselist=False, cascade="all, delete-orphan"
    )
    discarded_counter: Mapped[DiscardedCounter | None] = relationship(
        back_populates="business", uselist=False, cascade="all, delete-orphan"
    )


class BusinessProfile(Base):
    __tablename__ = "business_profiles"
    __table_args__ = (
        UniqueConstraint("business_id"),
        CheckConstraint("owner_language ~ '^[a-z]{2}$'", name="owner_language_format"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    audience: Mapped[Any] = _jsonb_default(list)
    topics: Mapped[Any] = _jsonb_default(list)
    trusted_sources: Mapped[Any] = _jsonb_default(list)
    voice_samples: Mapped[Any] = _jsonb_default(list)
    hard_rules: Mapped[Any] = _jsonb_default(list)
    # IANA zone used to tell the models what "today" is (capture spec, Requirement 12).
    timezone: Mapped[str] = mapped_column(
        String, nullable=False, default="America/Los_Angeles", server_default="America/Los_Angeles"
    )
    # Business data the industry's rules need (for example a license number): string values, declared by the style pack.
    rule_data: Mapped[Any] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    # Language of the owner's UI and of advice written for the owner ("en" or "es").
    owner_language: Mapped[str] = mapped_column(
        String(8), nullable=False, default="en", server_default="en"
    )
    # Public contact facts a post may use ({"phone", "website", "email"}, only those set).
    business_facts: Mapped[Any] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    # Languages of a new post unless a request names others, in order; [] means every language of the pack.
    # (``server_default`` mirrors revision 0005, which created the column with it; the model had left it out, so ``alembic check``
    # reported a pending change on a database that was already correct. Model only: no DDL changes.)
    default_languages: Mapped[Any] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    # What the owner wrote for the public: {"services": [...], "hours": [...], "areas": [...]} (lean-base, revision 0008).
    # The only free text of the profile that may be said to a stranger (with the name and the contact facts).
    public_info: Mapped[Any] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    created_at: Mapped[dt.datetime] = _created_at()
    updated_at: Mapped[dt.datetime] = _updated_at()

    business: Mapped[Business] = relationship(back_populates="profile")


class DiscardedCounter(Base):
    __tablename__ = "discarded_counters"
    __table_args__ = (UniqueConstraint("business_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
    count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    business: Mapped[Business] = relationship(back_populates="discarded_counter")


class Capture(Base):
    __tablename__ = "captures"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('manual','mcp','extension')", name="source_type_valid"
        ),
        CheckConstraint(
            "source_url = '' OR source_url ~ '^https?://'", name="source_url_http"
        ),
        CheckConstraint(
            "classification = 'business_relevant'",
            name="classification_business_relevant",
        ),
        CheckConstraint("media_type IN ('','photo')", name="media_type_valid"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
    source_type: Mapped[str] = mapped_column(String, nullable=False, default="manual")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    classification: Mapped[str] = mapped_column(
        String, nullable=False, default="business_relevant"
    )
    # Origin (capture spec): where the capture came from and whether the owner can vouch for it.
    source_url: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    source_title: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    origin_app: Mapped[str] = mapped_column(
        String, nullable=False, default="", server_default=""
    )
    captured_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # List of {"url", "title"}; the first entry equals source_url / source_title.
    sources: Mapped[Any] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    # Media: "" for a text capture, "photo" for a photo capture. The bytes live in
    # ``capture_photos``; ``photo_description`` is the filtered description, ``owner_note`` the owner's words.
    media_type: Mapped[str] = mapped_column(String, nullable=False, default="", server_default="")
    owner_note: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    photo_description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    created_at: Mapped[dt.datetime] = _created_at()


class CapturePhoto(Base):
    """The sanitized JPEG of a photo capture. Written in the capture's transaction; removed with it."""

    __tablename__ = "capture_photos"

    capture_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("captures.id", ondelete="CASCADE"), primary_key=True
    )
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[dt.datetime] = _created_at()


class Idea(Base):
    __tablename__ = "ideas"
    __table_args__ = (
        CheckConstraint("status IN ('new','used','rejected')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="new", server_default="new"
    )
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    summary: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    created_at: Mapped[dt.datetime] = _created_at()
    updated_at: Mapped[dt.datetime] = _updated_at()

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

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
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
    created_at: Mapped[dt.datetime] = _created_at()
    updated_at: Mapped[dt.datetime] = _updated_at()

    claims: Mapped[list[Claim]] = relationship(
        back_populates="content_post", cascade="all, delete-orphan"
    )
    advisory_flags: Mapped[list[AdvisoryFlag]] = relationship(
        back_populates="content_post", cascade="all, delete-orphan"
    )


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[uuid.UUID] = _uuid_pk()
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
    created_at: Mapped[dt.datetime] = _created_at()

    content_post: Mapped[ContentPost] = relationship(back_populates="claims")
    # The cited capture, for the origin shown with each claim. ``raise_on_sql`` makes an
    # unloaded read fail loudly instead of hitting the database in async code; the
    # repository eager-loads it.
    source: Mapped[Capture | None] = relationship(
        "Capture", viewonly=True, lazy="raise_on_sql", foreign_keys=[source_capture_id]
    )


class AdvisoryFlag(Base):
    __tablename__ = "advisory_flags"

    id: Mapped[uuid.UUID] = _uuid_pk()
    content_post_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("content_posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[dt.datetime] = _created_at()

    content_post: Mapped[ContentPost] = relationship(back_populates="advisory_flags")


class OwnerEdit(Base):
    __tablename__ = "owner_edits"

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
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
    created_at: Mapped[dt.datetime] = _created_at()


class NebiusCallLog(Base):
    __tablename__ = "nebius_call_logs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
    model_id: Mapped[str] = mapped_column(String, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost: Mapped[Decimal] = mapped_column(Numeric(12, 8), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    purpose: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[dt.datetime] = _created_at()


class ApiToken(Base):
    """A per-business access token, stored only as a hash (capture spec, Requirement 7)."""

    __tablename__ = "api_tokens"
    __table_args__ = (
        CheckConstraint("label IN ('mcp','extension','pwa')", name="label_valid"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
    label: Mapped[str] = mapped_column(String, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[dt.datetime] = _created_at()
    last_used_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class RateEvent(Base):
    """One accepted capture or generation of a token, for the sliding-hour limit."""

    __tablename__ = "rate_events"
    __table_args__ = (
        CheckConstraint("kind IN ('capture','generation')", name="kind_valid"),
        Index("ix_rate_events_token_kind_created", "token_id", "kind", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("api_tokens.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[dt.datetime] = _created_at()


class OwnerHandoff(Base):
    """An item an app leaves for the owner to see and act on (a quote request to call back, a post waiting for approval).

    ``details`` may hold what a customer typed: it is never written to a log (see ``agentbu.tools.handoff``).
    """

    __tablename__ = "owner_handoffs"
    __table_args__ = (
        CheckConstraint("status IN ('open','seen','done')", name="status_valid"),
        Index("ix_owner_handoffs_business_status_created", "business_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    business_id: Mapped[uuid.UUID] = _business_fk()
    # The plugin name of the app that made it, and a kind the app chooses ("quote_request", ...).
    app: Mapped[str] = mapped_column(String, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="open", server_default="open")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[Any] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    created_at: Mapped[dt.datetime] = _created_at()
    updated_at: Mapped[dt.datetime] = _updated_at()


class PublicRateEvent(Base):
    """One call to a public route, for the sliding-hour limits. ``key_hash`` is a keyed hash: no address is stored as text."""

    __tablename__ = "public_rate_events"
    __table_args__ = (
        CheckConstraint("scope IN ('ip','business','code_guess')", name="scope_valid"),
        Index("ix_public_rate_events_scope_key_created", "scope", "key_hash", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String, nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[dt.datetime] = _created_at()


__all__ = [
    "AdvisoryFlag",
    "ApiToken",
    "Base",
    "Business",
    "BusinessProfile",
    "Capture",
    "Claim",
    "ContentPost",
    "DiscardedCounter",
    "Idea",
    "IdeaCapture",
    "NebiusCallLog",
    "OwnerEdit",
    "OwnerHandoff",
    "PublicRateEvent",
    "RateEvent",
]
