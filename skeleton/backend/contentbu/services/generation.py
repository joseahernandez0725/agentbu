"""Content generation service: idea -> sourced, rule-checked draft post.

Flow of :func:`generate_content`::

    load idea (must be ``new``; status untouched) + memory
    -> generator (network from the style pack)
    -> resolve claims (drop unsourced ones, report why)
    -> deterministic rule check (never blocks saving)
    -> advisory LLM review (never changes deterministic compliance)
    -> save_post(..., mark_idea_used=True): post + claims + flags + idea=used
       in ONE transaction

Failure semantics: everything before the final save is read-only or pure, so
any error raised by the generator or reviewer (e.g. a Nebius error) leaves no
post and the idea stays ``new``, ready to be selected again. A non-compliant
post is still saved as a draft, flagged ``deterministic_compliant=False`` with
its reason, so the owner can edit it (Req 11.3).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from contentbu.checks import failed_checks_payload, non_compliance_reason
from contentbu.components.protocols import Generator, LLMReviewer
from contentbu.repository import (
    AdvisoryFlagInput,
    ClaimInput,
    MemoryRepository,
    PostInput,
)
from contentbu.schemas import (
    BusinessProfileOut,
    CaptureOut,
    ContentPostOut,
    GenerationMemory,
    IdeaOut,
    OwnerEditMemory,
)
from contentbu.captions import compose_caption
from contentbu.services.claims import (
    DroppedWithReason,
    resolve_claims_detailed,
)
from contentbu.services.postcheck import run_post_checks
from contentbu.services.texts import normalize_raw_post
from contentbu.style.capabilities import resolve_post_languages
from contentbu.style.types import StylePack


class InvalidTransitionError(Exception):
    """The requested state change is not allowed from the current status (maps to 409).

    ``current_status`` (when known) is the entity's status at the time of the
    refusal, so the API can report it.
    """

    def __init__(self, message: str = "", current_status: str | None = None) -> None:
        super().__init__(message)
        self.current_status = current_status


class UnknownNetworkError(ValueError):
    """The network slug is not defined by the business's style pack."""

    def __init__(self, slug: str, pack_slug: str) -> None:
        super().__init__(f"unknown network {slug!r} for style pack {pack_slug!r}")
        self.slug = slug


@dataclass(frozen=True)
class GenerationDeps:
    """Explicit dependencies of :func:`generate_content` (inject fakes in tests)."""

    repository: MemoryRepository
    generator: Generator
    llm_reviewer: LLMReviewer
    style_pack: StylePack


@dataclass(frozen=True)
class DroppedClaim:
    """A claim removed because its source did not resolve (Req 8.4)."""

    text: str
    source_capture_id: str
    reason: str
    code: str = ""


@dataclass(frozen=True)
class GenerationResult:
    post: ContentPostOut
    dropped_claims: tuple[DroppedClaim, ...] = ()


def _dropped(item: DroppedWithReason) -> DroppedClaim:
    return DroppedClaim(
        text=item.claim.text,
        source_capture_id=item.claim.source_capture_id,
        reason=item.reason,
        code=item.code,
    )


async def generate_content(
    deps: GenerationDeps,
    business_id: UUID,
    idea_id: UUID,
    network_slug: str,
    languages: Sequence[str] | None = None,
) -> GenerationResult:
    repo = deps.repository
    pack = deps.style_pack

    # 1. Idea: NotFoundError if missing/foreign; conflict unless still new.
    idea = await repo.get_idea(business_id, idea_id)
    if idea.status != "new":
        raise InvalidTransitionError(
            f"idea {idea_id} is {idea.status!r}; only 'new' ideas can be generated",
            current_status=idea.status,
        )
    try:
        network = pack.network(network_slug)
    except KeyError:
        raise UnknownNetworkError(network_slug, pack.slug) from None

    # 2. Memory. Everything is converted to ORM-free schemas.
    idea_out = IdeaOut.model_validate(idea)
    captures = [CaptureOut.model_validate(c) for c in idea.captures]
    # The post's photo: the idea's first photo capture, by creation time. Fixed here, for good.
    photos = sorted((c for c in captures if c.media_type == "photo"), key=lambda c: (c.created_at, str(c.id)))
    photo_capture_id = photos[0].id if photos else None
    profile = BusinessProfileOut.model_validate(await repo.get_profile(business_id))
    # The post's languages: the request's, else the business's default, else everything the pack supports.
    # An invalid request fails here, before any Nebius call.
    languages = resolve_post_languages(pack, languages, profile.default_languages)
    edits = await repo.list_owner_edits(business_id)
    rejected = await repo.list_rejected_ideas(business_id)
    memory = GenerationMemory(
        owner_edits=[
            OwnerEditMemory(
                previous_text=e.previous_text, new_text=e.new_text, language=e.language
            )
            for e in edits
        ],
        rejected_ideas=[r.title for r in rejected],
    )

    # 3. Generate (may raise a Nebius error: nothing has been written yet).
    raw = await deps.generator.generate(
        idea_out, captures, profile, memory, network, pack, languages=languages
    )

    # 4. Claims: keep only those whose source is one of this business's captures.
    trust = await repo.get_capture_trust(business_id)
    retained, dropped = resolve_claims_detailed(
        raw.claims,
        set(trust),
        unverified_ids={cid for cid, t in trust.items() if not t.verified},
        query_ids={cid for cid, t in trust.items() if t.search_query},
        own_ids={cid for cid, t in trust.items() if t.own},
    )

    # 5. Deterministic rules (blocking-by-flag, not by refusal to save).
    # The texts come in the pack's language order; a bad multi-language answer raises before any write.
    texts = normalize_raw_post(raw, languages)
    caption = compose_caption(texts, languages)
    report = run_post_checks(
        pack, profile.rule_data, texts, retained, network, tuple(profile.business_facts.as_dict().values())
    )

    # 6. Advisory review of the Caption (may raise a Nebius error: still nothing written).
    flags = await deps.llm_reviewer.review(caption, pack, owner_language=profile.owner_language)

    # 7. One transaction: post + claims + flags + idea -> used.
    saved = await repo.save_post(
        business_id,
        PostInput(
            idea_id=idea_id,
            post_text=texts[languages[0]],
            texts=tuple(texts.items()),
            network=network.slug,
            deterministic_compliant=report.compliant,
            non_compliance_reason=non_compliance_reason(report),
            failed_checks=tuple(failed_checks_payload(report)),
            claims=tuple(
                ClaimInput(text=c.text, source_capture_id=c.source_capture_id)
                for c in retained
            ),
            advisory_flags=tuple(
                AdvisoryFlagInput(rule=f.rule, reason=f.reason) for f in flags
            ),
            photo_capture_id=photo_capture_id,
        ),
        mark_idea_used=True,
    )
    return GenerationResult(
        post=ContentPostOut.model_validate(saved),
        dropped_claims=tuple(_dropped(c) for c in dropped),
    )


__all__ = [
    "DroppedClaim",
    "GenerationDeps",
    "GenerationResult",
    "InvalidTransitionError",
    "UnknownNetworkError",
    "generate_content",
]
