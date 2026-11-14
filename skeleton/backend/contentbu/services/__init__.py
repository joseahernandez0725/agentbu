"""Pipeline orchestration / service layer."""
from contentbu.services.capture import CaptureDeps, submit_capture
from contentbu.services.claims import (
    SEARCH_QUERY_REASON,
    UNRESOLVED_SOURCE_REASON,
    dropped_reason,
    resolve_claims,
    resolve_claims_detailed,
)
from contentbu.services.edit import EditDeps, EmptyPostTextError, UnknownLanguageError, edit_post
from contentbu.services.sources import SourceDeps, add_sources
from contentbu.services.status import approve_post, mark_posted, reject_idea
from contentbu.services.generation import (
    DroppedClaim,
    GenerationDeps,
    GenerationResult,
    InvalidTransitionError,
    UnknownNetworkError,
    generate_content,
)

__all__ = [
    "SEARCH_QUERY_REASON",
    "UNRESOLVED_SOURCE_REASON",
    "CaptureDeps",
    "DroppedClaim",
    "EditDeps",
    "EmptyPostTextError",
    "UnknownLanguageError",
    "edit_post",
    "SourceDeps",
    "add_sources",
    "approve_post",
    "mark_posted",
    "reject_idea",
    "GenerationDeps",
    "GenerationResult",
    "InvalidTransitionError",
    "UnknownNetworkError",
    "generate_content",
    "dropped_reason",
    "resolve_claims",
    "resolve_claims_detailed",
    "submit_capture",
]
