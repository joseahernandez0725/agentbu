"""Add research to an idea: link one more capture of the business to an idea that is still ``new``.

The owner combines what a photo shows with something they researched (the work photo plus the rebate they looked up).
Nothing is generated here and no Nebius call is made. The rules, in the order they are checked (the first that fails wins):

1. the idea and the capture must belong to the business (``NotFoundError``, 404, so another business's ids leak nothing);
2. the idea must still be ``new`` (``InvalidTransitionError``, 409);
3. the capture must be research (``ResearchNotEligibleError``, 422): not a photo, not a search query (a topic, never a
   source), business relevant, and not already one of the idea's captures.

The repository repeats the status and duplicate checks under a lock on the idea row, so a generation that runs at the
same moment cannot leave a link on an idea that is already used.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from contentbu.origin import is_search_query_origin
from contentbu.repository import AlreadyAttachedError, MemoryRepository, StatusConflictError
from contentbu.schemas import IdeaOut
from contentbu.services.generation import InvalidTransitionError

# Why a capture is not research. Stable values: the API returns one as ``reason`` next to ``research_not_eligible``.
REASON_PHOTO = "photo"
REASON_SEARCH_QUERY = "search_query"
REASON_NOT_BUSINESS = "not_business"
REASON_ALREADY_ATTACHED = "already_attached"
REASONS = (REASON_PHOTO, REASON_SEARCH_QUERY, REASON_NOT_BUSINESS, REASON_ALREADY_ATTACHED)


class ResearchNotEligibleError(ValueError):
    """The capture cannot be attached as research (maps to 422 ``research_not_eligible``)."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"this capture cannot be added as research ({reason})")
        self.reason = reason


@dataclass(frozen=True)
class ResearchCandidate:
    """The facts about a capture that decide whether it is research (a pure view, so it is easy to test)."""

    media_type: str
    source_type: str
    origin_app: str
    classification: str


def ineligible_reason(candidate: ResearchCandidate, already_attached: bool) -> str | None:
    """The first reason the capture is not research, or None when it is."""
    if candidate.media_type != "":
        return REASON_PHOTO
    if is_search_query_origin(candidate.source_type, candidate.origin_app):
        return REASON_SEARCH_QUERY
    if candidate.classification != "business_relevant":
        return REASON_NOT_BUSINESS
    if already_attached:
        return REASON_ALREADY_ATTACHED
    return None


async def attach_research(
    repo: MemoryRepository, business_id: UUID, idea_id: UUID, capture_id: UUID
) -> IdeaOut:
    idea = await repo.get_idea(business_id, idea_id)  # NotFoundError: missing or another business's
    capture = await repo.get_capture(business_id, capture_id)  # NotFoundError: missing or another business's
    if idea.status != "new":
        raise InvalidTransitionError(
            f"idea {idea_id} is {idea.status!r}; research can only be added to a 'new' idea",
            current_status=idea.status,
        )
    reason = ineligible_reason(
        ResearchCandidate(capture.media_type, capture.source_type, capture.origin_app, capture.classification),
        already_attached=any(c.id == capture_id for c in idea.captures),
    )
    if reason is not None:
        raise ResearchNotEligibleError(reason)
    try:
        saved = await repo.attach_capture_to_idea(business_id, idea_id, capture_id)
    except StatusConflictError as exc:  # the idea was used or rejected while we checked
        raise InvalidTransitionError(
            f"idea {idea_id} is {exc.current_status!r}; research can only be added to a 'new' idea",
            current_status=exc.current_status,
        ) from None
    except AlreadyAttachedError:  # lost a race with the same request
        raise ResearchNotEligibleError(REASON_ALREADY_ATTACHED) from None
    return IdeaOut.model_validate(saved)


__all__ = [
    "REASONS",
    "ResearchCandidate",
    "ResearchNotEligibleError",
    "attach_research",
    "ineligible_reason",
]
