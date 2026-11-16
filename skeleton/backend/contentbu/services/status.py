"""Status transition services: approve / mark posted / reject idea.

The allowed transitions live in one place (:data:`IDEA_TRANSITIONS`,
:data:`POST_TRANSITIONS`). Each service validates against them, then applies
the change with a conditional UPDATE in the repository, so two concurrent
callers cannot both succeed from a stale read. An invalid transition raises
:class:`InvalidTransitionError` carrying ``current_status`` and changes nothing.
Missing or foreign ids raise ``NotFoundError`` (no existence leak).

``approved -> draft`` is the edit transition; it is implemented by
``apply_post_edit`` (see ``edit_post``) and only listed here as the single
source of truth.
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from contentbu.posted_link import require_posted_link
from contentbu.repository import MemoryRepository, StatusConflictError
from contentbu.schemas import ContentPostOut, IdeaOut
from contentbu.services.generation import InvalidTransitionError, UnknownNetworkError
from contentbu.style.types import StylePack

IDEA_TRANSITIONS: frozenset[tuple[str, str]] = frozenset(
    {
        ("new", "used"),  # generation
        ("new", "rejected"),  # reject_idea
    }
)

POST_TRANSITIONS: frozenset[tuple[str, str]] = frozenset(
    {
        ("draft", "approved"),  # approve_post
        ("approved", "posted"),  # mark_posted
        ("approved", "draft"),  # edit (apply_post_edit)
    }
)


def _invalid(kind: str, entity_id: UUID, current: str, target: str) -> InvalidTransitionError:
    return InvalidTransitionError(
        f"{kind} {entity_id} is {current!r}; cannot move to {target!r}",
        current_status=current,
    )


async def _transition_post(
    repo: MemoryRepository, business_id: UUID, post_id: UUID, source: str, target: str
) -> ContentPostOut:
    assert (source, target) in POST_TRANSITIONS
    post = await repo.get_post(business_id, post_id)  # NotFoundError
    if (post.status, target) not in POST_TRANSITIONS or post.status != source:
        raise _invalid("post", post_id, post.status, target)
    try:
        saved = await repo.transition_post_status(business_id, post_id, source, target)
    except StatusConflictError as exc:  # lost a race
        raise _invalid("post", post_id, exc.current_status, target) from None
    return ContentPostOut.model_validate(saved)


async def approve_post(
    repo: MemoryRepository, business_id: UUID, post_id: UUID
) -> ContentPostOut:
    """``draft -> approved``. Deterministic violations block; advisory flags never do.

    A post with ``deterministic_compliant=False`` is refused with
    :class:`InvalidTransitionError` (409) whose message carries the stored
    non-compliance reason. The owner edits the post (``edit_post`` re-runs the
    checks) until it passes, then approves.
    """
    post = await repo.get_post(business_id, post_id)  # NotFoundError
    if post.status == "draft" and not post.deterministic_compliant:
        # Plain wording for the owner: no post id, no check slugs.
        reasons = [c.get("reason") for c in post.failed_checks if c.get("reason")]
        reason = " ".join(reasons) or post.non_compliance_reason or "A rule check failed."
        raise InvalidTransitionError(
            f"This post can't be approved yet. {reason}",
            current_status=post.status,
        )
    return await _transition_post(repo, business_id, post_id, "draft", "approved")


async def mark_posted(
    repo: MemoryRepository,
    business_id: UUID,
    post_id: UUID,
    url: str | None = None,
    pack: StylePack | None = None,
) -> ContentPostOut:
    """``approved -> posted``, stamping ``posted_at`` and, when given, the public link ``url``.
    * A post that fails a deterministic check is never published (409), even if it was approved before.
    * ``url`` must be an https link on one of the post's network's ``post_domains`` (``InvalidPostedLinkError``, 422);
      it needs the style ``pack`` to know them. A blank ``url`` means no link.
    The status, the date and the link are written by one conditional UPDATE.
    """
    post = await repo.get_post(business_id, post_id)  # NotFoundError
    if post.status == "approved" and not post.deterministic_compliant:
        reasons = [c.get("reason") for c in post.failed_checks if c.get("reason")]
        reason = " ".join(reasons) or post.non_compliance_reason or "A rule check failed."
        raise InvalidTransitionError(
            f"This post can't be marked as posted yet. {reason}", current_status=post.status
        )
    link = (url or "").strip() or None
    if link is not None and post.status == "approved":
        if pack is None:
            raise ValueError("a style pack is needed to check the link")
        try:
            network = pack.network(post.network)
        except KeyError:
            raise UnknownNetworkError(post.network, pack.slug) from None
        require_posted_link(link, network.post_domains)
    assert ("approved", "posted") in POST_TRANSITIONS
    if post.status != "approved":
        raise _invalid("post", post_id, post.status, "posted")
    try:
        saved = await repo.transition_post_status(
            business_id,
            post_id,
            "approved",
            "posted",
            extra={"posted_at": dt.datetime.now(dt.UTC), "posted_url": link},
        )
    except StatusConflictError as exc:  # lost a race
        raise _invalid("post", post_id, exc.current_status, "posted") from None
    return ContentPostOut.model_validate(saved)


async def reject_idea(
    repo: MemoryRepository, business_id: UUID, idea_id: UUID
) -> IdeaOut:
    """``new -> rejected``. The idea stays in memory as a rejected idea."""
    idea = await repo.get_idea(business_id, idea_id)  # NotFoundError
    if idea.status != "new" or ("new", "rejected") not in IDEA_TRANSITIONS:
        raise _invalid("idea", idea_id, idea.status, "rejected")
    try:
        saved = await repo.transition_idea_status(business_id, idea_id, "new", "rejected")
    except StatusConflictError as exc:
        raise _invalid("idea", idea_id, exc.current_status, "rejected") from None
    return IdeaOut.model_validate(saved)


__all__ = [
    "IDEA_TRANSITIONS",
    "POST_TRANSITIONS",
    "approve_post",
    "mark_posted",
    "reject_idea",
]
