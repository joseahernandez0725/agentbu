"""Owner edit service: the owner rewrites a post, memory and checks follow.

Flow of :func:`edit_post`::

    load post (business-scoped) -> reject if posted / blank text
    -> same text: no-op (returned unchanged, no Owner_Edit)
    -> deterministic checks on the new text (existing retained claims)
    -> advisory LLM review of the new text (when ``re_review``)
    -> apply_post_edit: text + compliance + flags + Owner_Edit + status=draft
       in ONE transaction

All Nebius work happens before the single write, so a reviewer error leaves
the post, its flags, its status and the owner edits untouched.

Design decision (identical text): an edit whose text equals the current text
is accepted but is a no-op. No Owner_Edit is stored (it would teach the
generator nothing), nothing is re-checked and the status is not changed.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from contentbu.checks import RuleChecker, failed_checks_payload, non_compliance_reason
from contentbu.components.protocols import LLMReviewer
from contentbu.repository import AdvisoryFlagInput, MemoryRepository
from contentbu.schemas import ContentPostOut, RetainedClaim
from contentbu.services.generation import InvalidTransitionError, UnknownNetworkError
from contentbu.style.types import StylePack


class EmptyPostTextError(ValueError):
    """The edited text is empty or whitespace-only (maps to 422)."""


@dataclass(frozen=True)
class EditDeps:
    """Explicit dependencies of :func:`edit_post` (inject fakes in tests)."""

    repository: MemoryRepository
    llm_reviewer: LLMReviewer
    style_pack: StylePack
    re_review: bool = True


async def edit_post(
    deps: EditDeps, business_id: UUID, post_id: UUID, new_text: str
) -> ContentPostOut:
    repo = deps.repository
    pack = deps.style_pack

    # 1. Load (NotFoundError if missing/foreign) and validate.
    post = await repo.get_post(business_id, post_id)
    if post.status == "posted":
        raise InvalidTransitionError(
            f"post {post_id} is 'posted'; posted posts cannot be edited",
            current_status="posted",
        )
    if not new_text.strip():
        raise EmptyPostTextError("post text must not be empty")
    previous_text = post.post_text
    if new_text == previous_text:
        return ContentPostOut.model_validate(post)
    try:
        network = pack.network(post.network)
    except KeyError:
        raise UnknownNetworkError(post.network, pack.slug) from None

    # Snapshot everything needed before any await that may expire the ORM row.
    trust = await repo.get_capture_trust(business_id)
    claims = [
        RetainedClaim(
            text=c.text,
            source_capture_id=c.source_capture_id,
            # An unknown capture cannot vouch for anything.
            verified=trust[c.source_capture_id].verified if c.source_capture_id in trust else False,
        )
        for c in post.claims
    ]
    current_flags = tuple(
        AdvisoryFlagInput(rule=f.rule, reason=f.reason) for f in post.advisory_flags
    )

    # 2. Deterministic rules on the edited text.
    report = RuleChecker(pack.deterministic_checks).check(new_text, claims, network)

    # 3. Advisory review (may raise a Nebius error: nothing written yet).
    if deps.re_review:
        flags = tuple(
            AdvisoryFlagInput(rule=f.rule, reason=f.reason)
            for f in await deps.llm_reviewer.review(new_text, pack)
        )
    else:
        flags = current_flags

    # 4. One transaction.
    saved = await repo.apply_post_edit(
        business_id,
        post_id,
        new_text,
        previous_text,
        report.compliant,
        non_compliance_reason(report),
        flags,
        tuple(failed_checks_payload(report)),
    )
    return ContentPostOut.model_validate(saved)


__all__ = ["EditDeps", "EmptyPostTextError", "edit_post"]
