"""Async, business-scoped data-access repository.

Every method takes a ``business_id`` and scopes its query by it, so
cross-business isolation is enforced at the data-access layer. Looking up an
idea or post that belongs to another business behaves exactly like looking up
one that does not exist: :class:`NotFoundError`, never a leak.

Each public method is one unit of work: it commits on success and rolls back on
failure. ``save_post`` writes the post, its claims, its advisory flags and
(optionally) the idea status change in a single transaction.

The ``*Input`` types are plain internal dataclasses, independent of the
Pydantic API schemas.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from agentbu.media.store import DbPhotoStore, PhotoStore
from agentbu.origin import is_own_material, is_search_query_origin
from agentbu.timeutil import DEFAULT_TIMEZONE
from agentbu.models import (
    AdvisoryFlag,
    Business,
    BusinessProfile,
    Capture,
    Claim,
    ContentPost,
    DiscardedCounter,
    Idea,
    IdeaCapture,
    NebiusCallLog,
    OwnerEdit,
)

IDEA_STATUSES = frozenset({"new", "used", "rejected"})
POST_STATUSES = frozenset({"draft", "approved", "posted"})


class StatusConflictError(Exception):
    """A conditional status transition found a different current status."""

    def __init__(self, current_status: str) -> None:
        super().__init__(f"current status is {current_status!r}")
        self.current_status = current_status


class NotFoundError(LookupError):
    """The entity does not exist for this business (or at all)."""


class PersonalCaptureError(ValueError):
    """Raised when asked to persist a capture that is not business-relevant."""


class AlreadyAttachedError(ValueError):
    """The capture is already one of the idea's captures."""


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
class PostComplianceUpdate:
    """New deterministic result of one post (used when a capture gains a source)."""

    post_id: UUID
    deterministic_compliant: bool
    non_compliance_reason: str | None
    failed_checks: tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class CaptureTrust:
    """What the rule checks need to know about a capture, never taken from the model."""

    verified: bool
    search_query: bool
    # The owner's own material (a photo, or a manual capture with no source link): see ``is_own_material``.
    own: bool = True


@dataclass(frozen=True)
class IdeaInput:
    title: str
    summary: str = ""
    capture_ids: tuple[UUID, ...] = ()
    status: str = "new"


@dataclass(frozen=True)
class ClaimInput:
    text: str
    source_capture_id: UUID


@dataclass(frozen=True)
class AdvisoryFlagInput:
    rule: str
    reason: str


@dataclass(frozen=True)
class PostInput:
    idea_id: UUID
    post_text: str
    network: str
    deterministic_compliant: bool
    non_compliance_reason: str | None = None
    failed_checks: tuple[dict[str, Any], ...] = ()
    # (language, text) pairs in the pack's language order; empty means ``[("en", post_text)]``.
    texts: tuple[tuple[str, str], ...] = ()
    claims: tuple[ClaimInput, ...] = field(default_factory=tuple)
    advisory_flags: tuple[AdvisoryFlagInput, ...] = field(default_factory=tuple)
    # The photo capture of the post (must belong to the business), or None.
    photo_capture_id: UUID | None = None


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

    async def list_posts_citing_capture(
        self, business_id: UUID, capture_id: UUID, statuses: tuple[str, ...]
    ) -> list[ContentPost]:
        """Posts of the business with at least one claim citing the capture, in ``statuses``."""
        ids = (
            select(ContentPost.id)
            .join(Claim, Claim.content_post_id == ContentPost.id)
            .where(
                ContentPost.business_id == business_id,
                Claim.source_capture_id == capture_id,
                ContentPost.status.in_(statuses),
            )
        )
        result = await self._session.scalars(
            select(ContentPost)
            .where(ContentPost.id.in_(ids))
            .options(
                selectinload(ContentPost.claims).selectinload(Claim.source),
                selectinload(ContentPost.advisory_flags),
            )
            .order_by(ContentPost.created_at, ContentPost.id)
            .execution_options(populate_existing=True)
        )
        return list(result)

    async def apply_capture_sources(
        self,
        business_id: UUID,
        capture_id: UUID,
        *,
        source_url: str,
        source_title: str,
        sources: tuple[dict[str, str], ...],
        verified: bool,
        post_updates: tuple[PostComplianceUpdate, ...] = (),
    ) -> Capture:
        """Store a capture's new sources/verified flag and re-checked posts in ONE transaction."""
        try:
            capture = await self.get_capture(business_id, capture_id)
            capture.source_url = source_url
            capture.source_title = source_title
            capture.sources = [dict(s) for s in sources]
            capture.verified = verified
            for update_ in post_updates:
                post = await self._get_post(business_id, update_.post_id)
                post.deterministic_compliant = update_.deterministic_compliant
                post.non_compliance_reason = update_.non_compliance_reason
                post.failed_checks = list(update_.failed_checks)
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return await self.get_capture(business_id, capture_id)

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

    # -- ideas -------------------------------------------------------------

    async def add_idea(self, business_id: UUID, idea: IdeaInput) -> Idea:
        if idea.status not in IDEA_STATUSES:
            raise ValueError(f"invalid idea status: {idea.status!r}")
        try:
            await self._require_captures(business_id, set(idea.capture_ids))
            row = Idea(
                business_id=business_id,
                title=idea.title,
                summary=idea.summary,
                status=idea.status,
            )
            self._session.add(row)
            await self._session.flush()
            for capture_id in dict.fromkeys(idea.capture_ids):
                self._session.add(IdeaCapture(idea_id=row.id, capture_id=capture_id))
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return await self._get_idea(business_id, row.id)

    async def get_idea(self, business_id: UUID, idea_id: UUID) -> Idea:
        """The idea with its captures; NotFoundError if missing or foreign."""
        return await self._get_idea(business_id, idea_id)

    async def attach_capture_to_idea(self, business_id: UUID, idea_id: UUID, capture_id: UUID) -> Idea:
        """Link one more capture of the business to an idea that is still ``new``.

        The idea row is locked for the check and the insert, so a generation that is marking the idea used cannot
        interleave: the idea is ``new`` when the link is written, or this raises. NotFoundError: the idea or the capture
        is missing or another business's. StatusConflictError: the idea is no longer ``new``. AlreadyAttachedError: the
        link exists. Nothing else is checked here (the service decides which captures are research).
        """
        try:
            idea = await self._session.scalar(
                select(Idea)
                .where(Idea.id == idea_id, Idea.business_id == business_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if idea is None:
                raise NotFoundError(f"idea {idea_id} not found")
            await self._require_captures(business_id, {capture_id})
            if idea.status != "new":
                raise StatusConflictError(idea.status)
            linked = await self._session.scalar(
                select(IdeaCapture.capture_id).where(
                    IdeaCapture.idea_id == idea_id, IdeaCapture.capture_id == capture_id
                )
            )
            if linked is not None:
                raise AlreadyAttachedError(str(capture_id))
            self._session.add(IdeaCapture(idea_id=idea_id, capture_id=capture_id))
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return await self._get_idea(business_id, idea_id)

    async def list_ideas(
        self, business_id: UUID, status: str | None = None
    ) -> list[Idea]:
        stmt = (
            select(Idea)
            .where(Idea.business_id == business_id)
            .options(selectinload(Idea.captures))
            .order_by(Idea.created_at, Idea.id)
        )
        if status is not None:
            stmt = stmt.where(Idea.status == status)
        result = await self._session.scalars(stmt)
        return list(result)

    async def update_idea_status(
        self, business_id: UUID, idea_id: UUID, status: str
    ) -> Idea:
        if status not in IDEA_STATUSES:
            raise ValueError(f"invalid idea status: {status!r}")
        try:
            idea = await self._get_idea(business_id, idea_id)
            idea.status = status
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return await self._get_idea(business_id, idea_id)

    async def list_rejected_ideas(self, business_id: UUID) -> list[Idea]:
        return await self.list_ideas(business_id, status="rejected")

    async def transition_idea_status(
        self, business_id: UUID, idea_id: UUID, from_status: str, to_status: str
    ) -> Idea:
        """Atomically move an idea ``from_status -> to_status``.

        A conditional ``UPDATE ... WHERE status = :from`` makes the check and
        the write one statement, so concurrent callers cannot both succeed from
        a stale read. Missing/foreign idea: NotFoundError. Status no longer
        ``from_status``: :class:`StatusConflictError` with the current status.
        """
        if from_status not in IDEA_STATUSES or to_status not in IDEA_STATUSES:
            raise ValueError(f"invalid idea status: {from_status!r} -> {to_status!r}")
        try:
            updated = await self._session.scalar(
                update(Idea)
                .where(
                    Idea.id == idea_id,
                    Idea.business_id == business_id,
                    Idea.status == from_status,
                )
                .values(status=to_status)
                .returning(Idea.id)
            )
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        idea = await self._get_idea(business_id, idea_id)
        if updated is None:
            raise StatusConflictError(idea.status)
        return idea

    # -- posts -------------------------------------------------------------

    async def save_post(
        self,
        business_id: UUID,
        post: PostInput,
        *,
        mark_idea_used: bool = False,
    ) -> ContentPost:
        """Save a draft post with claims and flags in one transaction.

        With ``mark_idea_used=True`` the idea is set to ``used`` in the same
        transaction, so either everything is stored or nothing is. The idea and
        every claim source must belong to ``business_id``.
        """
        try:
            idea = await self._get_idea(business_id, post.idea_id)
            await self._require_captures(
                business_id,
                {c.source_capture_id for c in post.claims}
                | ({post.photo_capture_id} if post.photo_capture_id else set()),
            )
            row = ContentPost(
                business_id=business_id,
                idea_id=post.idea_id,
                post_text=post.post_text,
                texts=[
                    {"language": lang, "text": text}
                    for lang, text in (post.texts or (("en", post.post_text),))
                ],
                network=post.network,
                photo_capture_id=post.photo_capture_id,
                status="draft",
                deterministic_compliant=post.deterministic_compliant,
                non_compliance_reason=post.non_compliance_reason,
                failed_checks=list(post.failed_checks),
                claims=[
                    Claim(text=c.text, source_capture_id=c.source_capture_id)
                    for c in post.claims
                ],
                advisory_flags=[
                    AdvisoryFlag(rule=f.rule, reason=f.reason)
                    for f in post.advisory_flags
                ],
            )
            self._session.add(row)
            if mark_idea_used:
                idea.status = "used"
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return await self._get_post(business_id, row.id)

    async def get_post(self, business_id: UUID, post_id: UUID) -> ContentPost:
        """The post with claims and flags; NotFoundError if missing or foreign."""
        return await self._get_post(business_id, post_id)

    async def list_posts(
        self, business_id: UUID, status: str | None = None
    ) -> list[ContentPost]:
        stmt = (
            select(ContentPost)
            .where(ContentPost.business_id == business_id)
            .options(
                selectinload(ContentPost.claims).selectinload(Claim.source),
                selectinload(ContentPost.advisory_flags),
            )
            .order_by(ContentPost.created_at, ContentPost.id)
            .execution_options(populate_existing=True)
        )
        if status is not None:
            stmt = stmt.where(ContentPost.status == status)
        return list(await self._session.scalars(stmt))

    async def apply_post_edit(
        self,
        business_id: UUID,
        post_id: UUID,
        new_text: str,
        previous_text: str,
        deterministic_compliant: bool,
        non_compliance_reason: str | None,
        advisory_flags: tuple[AdvisoryFlagInput, ...],
        failed_checks: tuple[dict[str, Any], ...] = (),
        *,
        texts: Sequence[tuple[str, str]] | None = None,
        edits: Sequence[tuple[str, str, str]] | None = None,
    ) -> ContentPost:
        """Apply an owner edit in ONE transaction.

        Updates the text and compliance fields, replaces the advisory flags,
        reverts the status to ``draft`` and inserts the Owner_Edit rows. Everything
        is stored or nothing is.

        ``texts`` is the full new (language, text) list in pack order; ``edits`` is one
        (language, previous, new) per changed language. Without them the edit is the
        single-language one of before: the first stored language's text is replaced.
        """
        try:
            post = await self._get_post(business_id, post_id)
            if texts is None:
                first = (post.texts[0]["language"] if post.texts else "en")
                texts = ((first, new_text),)
            if edits is None:
                edits = ((texts[0][0], previous_text, new_text),)
            post.post_text = new_text
            post.texts = [{"language": lang, "text": text} for lang, text in texts]
            post.deterministic_compliant = deterministic_compliant
            post.non_compliance_reason = non_compliance_reason
            post.failed_checks = list(failed_checks)
            post.status = "draft"
            post.advisory_flags = [
                AdvisoryFlag(rule=f.rule, reason=f.reason) for f in advisory_flags
            ]
            for language, prev, new in edits:
                self._session.add(
                    OwnerEdit(
                        business_id=business_id,
                        content_post_id=post_id,
                        previous_text=prev,
                        new_text=new,
                        language=language,
                    )
                )
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return await self._get_post(business_id, post_id)

    async def transition_post_status(
        self,
        business_id: UUID,
        post_id: UUID,
        from_status: str,
        to_status: str,
        extra: dict[str, object] | None = None,
    ) -> ContentPost:
        """Atomically move a post ``from_status -> to_status`` (see ideas).

        ``extra`` holds columns written in the same conditional UPDATE (``posted_at``, ``posted_url``), so the status never
        changes without them and two callers cannot both win.
        """
        if from_status not in POST_STATUSES or to_status not in POST_STATUSES:
            raise ValueError(f"invalid post status: {from_status!r} -> {to_status!r}")
        try:
            updated = await self._session.scalar(
                update(ContentPost)
                .where(
                    ContentPost.id == post_id,
                    ContentPost.business_id == business_id,
                    ContentPost.status == from_status,
                )
                .values(status=to_status, **(extra or {}))
                .returning(ContentPost.id)
            )
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        post = await self._get_post(business_id, post_id)
        if updated is None:
            raise StatusConflictError(post.status)
        return post

    # -- owner edits -------------------------------------------------------

    async def add_owner_edit(
        self, business_id: UUID, post_id: UUID, prev: str, new: str, language: str = "en"
    ) -> OwnerEdit:
        try:
            await self._get_post(business_id, post_id)
            row = OwnerEdit(
                business_id=business_id,
                content_post_id=post_id,
                previous_text=prev,
                new_text=new,
                language=language,
            )
            self._session.add(row)
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            raise
        return row

    async def list_owner_edits(
        self, business_id: UUID, post_id: UUID | None = None
    ) -> list[OwnerEdit]:
        stmt = (
            select(OwnerEdit)
            .where(OwnerEdit.business_id == business_id)
            .order_by(OwnerEdit.created_at, OwnerEdit.id)
        )
        if post_id is not None:
            stmt = stmt.where(OwnerEdit.content_post_id == post_id)
        return list(await self._session.scalars(stmt))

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

    async def _get_idea(self, business_id: UUID, idea_id: UUID) -> Idea:
        idea = await self._session.scalar(
            select(Idea)
            .where(Idea.id == idea_id, Idea.business_id == business_id)
            .options(selectinload(Idea.captures))
            .execution_options(populate_existing=True)
        )
        if idea is None:
            raise NotFoundError(f"idea {idea_id} not found")
        return idea

    async def _get_post(self, business_id: UUID, post_id: UUID) -> ContentPost:
        post = await self._session.scalar(
            select(ContentPost)
            .where(ContentPost.id == post_id, ContentPost.business_id == business_id)
            .options(
                selectinload(ContentPost.claims).selectinload(Claim.source),
                selectinload(ContentPost.advisory_flags),
            )
            .execution_options(populate_existing=True)
        )
        if post is None:
            raise NotFoundError(f"post {post_id} not found")
        return post

    async def _require_captures(self, business_id: UUID, ids: set[UUID]) -> None:
        """Raise NotFoundError unless every id is a capture of this business."""
        if not ids:
            return
        found = set(
            await self._session.scalars(
                select(Capture.id).where(
                    Capture.business_id == business_id, Capture.id.in_(ids)
                )
            )
        )
        missing = ids - found
        if missing:
            raise NotFoundError(f"capture(s) not found: {sorted(map(str, missing))}")


__all__ = [
    "AdvisoryFlagInput",
    "BusinessProfileInput",
    "CaptureInput",
    "CaptureTrust",
    "ClaimInput",
    "IdeaInput",
    "MemoryRepository",
    "NebiusLogInput",
    "NotFoundError",
    "PersonalCaptureError",
    "PostComplianceUpdate",
    "POST_STATUSES",
    "PostInput",
    "StatusConflictError",
]
