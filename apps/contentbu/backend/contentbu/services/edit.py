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

Several languages: ``new_texts`` may be a mapping ``{language: text}`` holding only the languages the
owner changed. The other languages keep their text, the checks and the review run over the new Caption,
and one Owner_Edit is stored per changed language (each with its language).

Design decision (identical text): an edit whose text equals the current text
is accepted but is a no-op. No Owner_Edit is stored (it would teach the
generator nothing), nothing is re-checked and the status is not changed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from contentbu.captions import compose_caption
from agentbu.checks import failed_checks_payload, non_compliance_reason
from contentbu.components.protocols import LLMReviewer
from contentbu.repository import AdvisoryFlagInput, ContentRepository
from agentbu.schemas import RetainedClaim
from contentbu.schemas import ContentPostOut
from contentbu.services.generation import InvalidTransitionError, UnknownNetworkError
from contentbu.postcheck import run_post_checks
from agentbu.style.capabilities import pack_languages
from contentbu.pack import StylePack


class EmptyPostTextError(ValueError):
    """The edited text is empty or whitespace-only (maps to 422)."""


class UnknownLanguageError(ValueError):
    """An edit names a language the style pack does not write posts in (maps to 422)."""


@dataclass(frozen=True)
class EditDeps:
    """Explicit dependencies of :func:`edit_post` (inject fakes in tests)."""

    repository: ContentRepository
    llm_reviewer: LLMReviewer
    style_pack: StylePack
    re_review: bool = True


async def edit_post(
    deps: EditDeps, business_id: UUID, post_id: UUID, new_texts: str | Mapping[str, str]
) -> ContentPostOut:
    """Apply the owner's edit. A plain string edits the first language (the single-language case)."""
    repo = deps.repository
    pack = deps.style_pack

    # 1. Load (NotFoundError if missing/foreign) and validate.
    post = await repo.get_post(business_id, post_id)
    # A post keeps the languages it was generated with, in that order (an older post has one text).
    languages = tuple(t["language"] for t in post.texts) or (pack_languages(pack)[0],)
    edits = {languages[0]: new_texts} if isinstance(new_texts, str) else dict(new_texts)
    if post.status == "posted":
        raise InvalidTransitionError(
            f"post {post_id} is 'posted'; posted posts cannot be edited",
            current_status="posted",
        )
    unknown = [lang for lang in edits if lang not in languages]
    if unknown or not edits:
        raise UnknownLanguageError("edit names a language this post is not written in")
    if any(not text.strip() for text in edits.values()):
        raise EmptyPostTextError("post text must not be empty")
    stored = {t["language"]: t["text"] for t in post.texts} or {languages[0]: post.post_text}
    current = {lang: stored.get(lang, "") for lang in languages}
    changed = {lang: text for lang, text in edits.items() if text != current[lang]}
    if not changed:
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
            own_material=trust[c.source_capture_id].own if c.source_capture_id in trust else False,
        )
        for c in post.claims
    ]
    current_flags = tuple(
        AdvisoryFlagInput(rule=f.rule, reason=f.reason) for f in post.advisory_flags
    )
    profile = await repo.get_profile(business_id)
    rule_data = dict(profile.rule_data)
    facts = tuple(dict(profile.business_facts).values())
    owner_language = profile.owner_language
    new_by_language = {lang: changed.get(lang, current[lang]) for lang in languages}
    caption = compose_caption(new_by_language, languages)

    # 2. Deterministic rules on the edited Caption.
    report = run_post_checks(pack, rule_data, new_by_language, claims, network, facts)

    # 3. Advisory review (may raise a Nebius error: nothing written yet).
    if deps.re_review:
        flags = tuple(
            AdvisoryFlagInput(rule=f.rule, reason=f.reason)
            for f in await deps.llm_reviewer.review(caption, pack, owner_language=owner_language)
        )
    else:
        flags = current_flags

    # 4. One transaction.
    saved = await repo.apply_post_edit(
        business_id,
        post_id,
        new_by_language[languages[0]],
        current[languages[0]],
        report.compliant,
        non_compliance_reason(report),
        flags,
        tuple(failed_checks_payload(report)),
        texts=tuple(new_by_language.items()),
        edits=tuple((lang, current[lang], text) for lang, text in changed.items()),
    )
    return ContentPostOut.model_validate(saved)


__all__ = ["EditDeps", "EmptyPostTextError", "UnknownLanguageError", "edit_post"]
