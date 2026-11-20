"""ContentBu's data access: ideas, posts with their claims and advisory flags, and owner edits.

``ContentRepository`` extends the base's :class:`agentbu.repository.MemoryRepository` (business, profile, captures, the
discarded counter, the Nebius call log) over the same session, so ContentBu's services keep calling one object. Every method
takes a ``business_id`` and scopes its query by it: an idea or post of another business behaves exactly like one that does not
exist (:class:`NotFoundError`). Each public method is one unit of work: it commits on success and rolls back on failure.

Moved from the base by the lean-base spec; the code of each method is unchanged.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from agentbu.models import Capture
from contentbu.models import (
    AdvisoryFlag,
    Claim,
    ContentPost,
    Idea,
    IdeaCapture,
    OwnerEdit,
)
from agentbu.repository import MemoryRepository, NotFoundError


IDEA_STATUSES = frozenset({"new", "used", "rejected"})
POST_STATUSES = frozenset({"draft", "approved", "posted"})


class StatusConflictError(Exception):
    """A conditional status transition found a different current status."""

    def __init__(self, current_status: str) -> None:
        super().__init__(f"current status is {current_status!r}")
        self.current_status = current_status


class AlreadyAttachedError(ValueError):
    """The capture is already one of the idea's captures."""


@dataclass(frozen=True)
class PostComplianceUpdate:
    """New deterministic result of one post (used when a capture gains a source)."""

    post_id: UUID
    deterministic_compliant: bool
    non_compliance_reason: str | None
    failed_checks: tuple[dict[str, Any], ...]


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


class ContentRepository(MemoryRepository):
    """Business-scoped persistence for ideas, posts, claims, advisory flags and owner edits (plus the base's)."""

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
    "AlreadyAttachedError",
    "ClaimInput",
    "ContentRepository",
    "IDEA_STATUSES",
    "IdeaInput",
    "POST_STATUSES",
    "PostComplianceUpdate",
    "PostInput",
    "StatusConflictError",
]
