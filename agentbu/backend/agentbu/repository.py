"""Async, business-scoped data-access repository of the base: business, profile, captures, the discarded counter and the
Nebius call log.

Every method takes a ``business_id`` and scopes its query by it, so
cross-business isolation is enforced at the data-access layer. Looking up a
row that belongs to another business behaves exactly like looking up one that
does not exist: :class:`NotFoundError`, never a leak.

Each public method is one unit of work: it commits on success and rolls back on
failure. An app that has its own tables subclasses :class:`MemoryRepository` over
the same session (``self._session``) and adds its methods there.

The ``*Input`` types are plain internal dataclasses, independent of the
Pydantic API schemas.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from agentbu.media.store import DbPhotoStore, PhotoStore
from agentbu.origin import is_own_material, is_search_query_origin
from agentbu.timeutil import DEFAULT_TIMEZONE
from agentbu.models import (
    Business,
    BusinessProfile,
    Capture,
    DiscardedCounter,
    NebiusCallLog,
)


class NotFoundError(LookupError):
    """The entity does not exist for this business (or at all)."""


class PersonalCaptureError(ValueError):
    """Raised when asked to persist a capture that is not business-relevant."""


# ---------------------------------------------------------------------------
# Input types (internal; not API schemas)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BusinessProfileInput:
    name: str
    description: str | None = None
    audience: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    trusted_sources: tuple[str, ...] = ()
    voice_samples: tuple[str, ...] = ()
    hard_rules: tuple[str, ...] = ()
    timezone: str = DEFAULT_TIMEZONE
    rule_data: Mapping[str, str] = field(default_factory=dict)
    owner_language: str = "en"
    business_facts: Mapping[str, str] = field(default_factory=dict)
    default_languages: tuple[str, ...] = ()
    # What the owner wrote for the public; ``None`` leaves the stored value as it is (a new profile starts empty).
    public_info: Mapping[str, Sequence[str]] | None = None


@dataclass(frozen=True)
class CaptureInput:
    content: str
    source_type: str = "manual"
    classification: str = "business_relevant"
    # Origin (capture spec). ``sources`` is a tuple of ``{"url", "title"}`` dicts.
    source_url: str = ""
    source_title: str = ""
    origin_app: str = ""
    captured_at: dt.datetime | None = None  # None -> now
    sources: tuple[dict[str, str], ...] = ()
    verified: bool = True
    # Media: "" or "photo", the owner's note and the filtered description.
    media_type: str = ""
    owner_note: str = ""
    photo_description: str = ""
    # The sanitized JPEG of a photo capture. Written to the photo store in the capture's transaction.
    photo_jpeg: bytes | None = field(default=None, repr=False)


@dataclass(frozen=True)
class CaptureTrust:
    """What the rule checks need to know about a capture, never taken from the model."""

    verified: bool
    search_query: bool
    # The owner's own material (a photo, or a manual capture with no source link): see ``is_own_material``.
    own: bool = True


@dataclass(frozen=True)
class NebiusLogInput:
    model_id: str
    input_tokens: int
    output_tokens: int
    estimated_cost: Decimal
    latency_ms: int
    purpose: str


# ---------------------------------------------------------------------------
# Repository
# ---------------------------------------------------------------------------


class MemoryRepository:
    """Business-scoped persistence for captures, ideas, posts, edits and logs."""

    def __init__(self, session: AsyncSession, photo_store: PhotoStore | None = None) -> None:
        self._session = session
        # The store joins this session's transaction, so a photo and its capture commit or roll back together.
        self._photo_store = photo_store or DbPhotoStore(session)

    @property
    def photo_store(self) -> PhotoStore:
        return self._photo_store

    # -- business + profile (seed) ------------------------------------------

    async def upsert_business_profile(
        self, style_pack: str, profile: BusinessProfileInput
    ) -> tuple[Business, BusinessProfile, bool]:
        """Create or update a business and its profile, in one transaction.

        There is no slug column, so a business is identified by the pair
        (``style_pack``, profile ``name``). If several match (pre-existing
        duplicates), the oldest one is updated. Returns
        ``(business, profile, created)``.
        """
        try:
            found = await self._session.execute(
                select(Business, BusinessProfile)
                .join(BusinessProfile, BusinessProfile.business_id == Business.id)
                .where(
                    Business.style_pack == style_pack,
                    BusinessProfile.name == profile.name,
                )
                .order_by(Business.created_at, Business.id)
                .limit(1)
                .execution_options(populate_existing=True)
            )
            row = found.first()
            created = row is None
            if row is None:
                business = Business(style_pack=style_pack)
                self._session.add(business)
                await self._session.flush()
                prof = BusinessProfile(business_id=business.id, name=profile.name)
                self._session.add(prof)
            else:
                business, prof = row
            prof.description = profile.description
            prof.audience = list(profile.audience)
            prof.topics = list(profile.topics)
            prof.trusted_sources = list(profile.trusted_sources)
            prof.voice_samples = list(profile.voice_samples)
            prof.hard_rules = list(profile.hard_rules)
            prof.timezone = profile.timezone
            prof.rule_data = dict(profile.rule_data)
            prof.owner_language = profile.owner_language
            prof.business_facts = dict(profile.business_facts)
            prof.default_languages = list(profile.default_languages)
            if profile.public_info is not None:
                prof.public_info = {k: list(v) for k, v in profile.public_info.items()}
            elif created:
                prof.public_info = {}
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return business, prof, created

    async def get_business(self, business_id: UUID) -> Business:
        """The business row; NotFoundError if absent."""
        business = await self._session.scalar(
            select(Business)
            .where(Business.id == business_id)
            .execution_options(populate_existing=True)
        )
        if business is None:
            raise NotFoundError(f"business not found: {business_id}")
        return business

    async def update_profile(
        self, business_id: UUID, profile: BusinessProfileInput
    ) -> BusinessProfile:
        """Replace the profile fields of an existing business (NotFoundError if absent)."""
        try:
            prof = await self.get_profile(business_id)
            prof.name = profile.name
            prof.description = profile.description
            prof.audience = list(profile.audience)
            prof.topics = list(profile.topics)
            prof.trusted_sources = list(profile.trusted_sources)
            prof.voice_samples = list(profile.voice_samples)
            prof.hard_rules = list(profile.hard_rules)
            prof.timezone = profile.timezone
            prof.rule_data = dict(profile.rule_data)
            prof.owner_language = profile.owner_language
            prof.business_facts = dict(profile.business_facts)
            prof.default_languages = list(profile.default_languages)
            if profile.public_info is not None:
                prof.public_info = {k: list(v) for k, v in profile.public_info.items()}
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return await self.get_profile(business_id)

    async def get_style_pack_slug(self, business_id: UUID) -> str:
        """The industry slug in ``businesses.style_pack``; NotFoundError if absent."""
        slug = await self._session.scalar(
            select(Business.style_pack).where(Business.id == business_id)
        )
        if slug is None:
            raise NotFoundError(f"business not found: {business_id}")
        return slug

    async def get_profile(self, business_id: UUID) -> BusinessProfile:
        """The business's profile; NotFoundError if it has none."""
        profile = await self._session.scalar(
            select(BusinessProfile)
            .where(BusinessProfile.business_id == business_id)
            .execution_options(populate_existing=True)
        )
        if profile is None:
            raise NotFoundError(f"business profile not found: {business_id}")
        return profile

    # -- captures ----------------------------------------------------------

    async def add_capture(self, business_id: UUID, capture: CaptureInput) -> Capture:
        # Privacy boundary: personal captures are never persisted. The DB CHECK
        # constraint is only the backstop for this guard.
        if capture.classification != "business_relevant":
            raise PersonalCaptureError(
                "only business_relevant captures may be persisted"
            )
        # Refuse an inconsistent photo capture before anything joins the session.
        if capture.media_type == "photo" and not capture.photo_jpeg:
            raise ValueError("a photo capture needs its photo bytes")
        if capture.media_type != "photo" and capture.photo_jpeg is not None:
            raise ValueError("photo bytes given for a capture that is not a photo")
        row = Capture(
            business_id=business_id,
            source_type=capture.source_type,
            content=capture.content,
            classification=capture.classification,
            source_url=capture.source_url,
            source_title=capture.source_title,
            origin_app=capture.origin_app,
            captured_at=capture.captured_at or dt.datetime.now(dt.UTC),
            sources=[dict(link) for link in capture.sources],
            verified=capture.verified,
            media_type=capture.media_type,
            owner_note=capture.owner_note,
            photo_description=capture.photo_description,
        )
        self._session.add(row)
        if capture.media_type == "photo":
            assert capture.photo_jpeg is not None
            try:
                await self._session.flush()  # the capture id exists; the photo row joins this transaction
                await self._photo_store.put(row.id, capture.photo_jpeg)
            except Exception:
                await self._session.rollback()
                raise
        await self._commit()
        return row

    async def list_captures(self, business_id: UUID) -> list[Capture]:
        result = await self._session.scalars(
            select(Capture)
            .where(Capture.business_id == business_id)
            .order_by(Capture.created_at, Capture.id)
        )
        return list(result)

    async def get_capture_ids(self, business_id: UUID) -> set[UUID]:
        result = await self._session.scalars(
            select(Capture.id).where(Capture.business_id == business_id)
        )
        return set(result)

    async def get_capture(self, business_id: UUID, capture_id: UUID) -> Capture:
        """The capture; NotFoundError if missing or another business's."""
        row = await self._session.scalar(
            select(Capture)
            .where(Capture.id == capture_id, Capture.business_id == business_id)
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise NotFoundError(f"capture {capture_id} not found")
        return row

    async def get_capture_trust(self, business_id: UUID) -> dict[UUID, CaptureTrust]:
        """Verified / search-query status of every capture of the business, by id."""
        rows = await self._session.execute(
            select(
                Capture.id,
                Capture.verified,
                Capture.source_type,
                Capture.origin_app,
                Capture.media_type,
                Capture.source_url,
                Capture.sources,
            ).where(Capture.business_id == business_id)
        )
        return {
            cid: CaptureTrust(
                verified=verified,
                search_query=is_search_query_origin(source_type, origin_app),
                own=is_own_material(media_type, source_type, bool(source_url) or bool(sources)),
            )
            for cid, verified, source_type, origin_app, media_type, source_url, sources in rows
        }

    async def get_discarded_count(self, business_id: UUID) -> int:
        """Current Discarded_Counter (0 when nothing was discarded yet)."""
        count = await self._session.scalar(
            select(DiscardedCounter.count).where(
                DiscardedCounter.business_id == business_id
            )
        )
        return count or 0

    async def increment_discarded(self, business_id: UUID) -> int:
        """Atomically bump the discarded counter (creating it if missing)."""
        stmt = (
            pg_insert(DiscardedCounter)
            .values(business_id=business_id, count=1)
            .on_conflict_do_update(
                index_elements=[DiscardedCounter.business_id],
                set_={"count": DiscardedCounter.count + 1},
            )
            .returning(DiscardedCounter.count)
        )
        try:
            count = (await self._session.execute(stmt)).scalar_one()
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return count

    # -- Nebius logs -------------------------------------------------------

    async def log_nebius_call(self, business_id: UUID, entry: NebiusLogInput) -> None:
        self._session.add(
            NebiusCallLog(
                business_id=business_id,
                model_id=entry.model_id,
                input_tokens=entry.input_tokens,
                output_tokens=entry.output_tokens,
                estimated_cost=entry.estimated_cost,
                latency_ms=entry.latency_ms,
                purpose=entry.purpose,
            )
        )
        await self._commit()

    async def list_nebius_logs(self, business_id: UUID) -> list[NebiusCallLog]:
        result = await self._session.scalars(
            select(NebiusCallLog)
            .where(NebiusCallLog.business_id == business_id)
            .order_by(NebiusCallLog.created_at, NebiusCallLog.id)
        )
        return list(result)

    async def nebius_cost_since(self, since: dt.datetime, purpose_prefix: str | None = None) -> Decimal:
        """Estimated Nebius cost of **every business** since ``since`` (UTC), optionally only calls whose purpose starts with
        ``purpose_prefix`` (the budget groups of public access and judges).

        Deliberately not business-scoped: the daily cost cap protects one deployment's one Nebius account, so it counts
        all calls. It reads one number and no business data.
        """
        query = select(func.coalesce(func.sum(NebiusCallLog.estimated_cost), 0)).where(NebiusCallLog.created_at >= since)
        if purpose_prefix:
            query = query.where(NebiusCallLog.purpose.startswith(purpose_prefix, autoescape=True))
        total = await self._session.scalar(query)
        return Decimal(total or 0)

    # -- helpers -----------------------------------------------------------

    async def _commit(self) -> None:
        try:
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise


__all__ = [
    "BusinessProfileInput",
    "CaptureInput",
    "CaptureTrust",
    "MemoryRepository",
    "NebiusLogInput",
    "NotFoundError",
    "PersonalCaptureError",
]
