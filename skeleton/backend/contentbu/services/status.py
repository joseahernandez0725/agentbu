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

from uuid import UUID

from contentbu.repository import MemoryRepository, StatusConflictError
from contentbu.schemas import ContentPostOut, IdeaOut
from contentbu.services.generation import InvalidTransitionError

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
    repo: MemoryRepository, business_id: UUID, post_id: UUID
) -> ContentPostOut:
    """``approved -> posted``."""
    return await _transition_post(repo, business_id, post_id, "approved", "posted")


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
