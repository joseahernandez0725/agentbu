"""Nebius-backed ``LLMReviewer`` (task 5.6, Requirements 10.3, 10.4).

Like the classifier/generator, one instance is created per business: the
``business_id`` (needed by ``NebiusClient.complete`` for call logging) is bound
at construction, while the style pack arrives per ``review`` call.

Advisory only: a flag never raises and never blocks. Decisions:

* Only entries with ``flagged=true`` are returned, in the model's order,
  deduplicated by rule (first occurrence wins).
* Entries whose ``rule`` is not one of the pack's advisory rule slugs are
  ignored: the model must not invent rules.
* A flagged entry with an empty/blank reason gets ``GENERIC_REASON`` because
  ``AdvisoryFlag`` requires a non-empty reason.
* A pack without advisory rules returns ``[]`` without calling Nebius.
* Client errors (timeout/parse/API) propagate unchanged; the service decides.
* Owner content is only placed in the prompt; it is never logged here.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from contentbu.components.nebius import NebiusClient
from contentbu.components.protocols import AdvisoryFlag
from contentbu.config import Settings
from contentbu.style.types import StylePack

LLM_REVIEW_PURPOSE = "llm_review"
GENERIC_REASON = "Flagged by reviewer"


class ReviewFlagEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule: str
    flagged: bool
    reason: str = ""


class ReviewResponse(BaseModel):
    """Structured output: ``{"flags": [{"rule", "flagged", "reason"}]}``."""

    model_config = ConfigDict(extra="forbid")

    flags: list[ReviewFlagEntry]


class NebiusLLMReviewer:
    def __init__(self, client: NebiusClient, settings: Settings, *, business_id: UUID) -> None:
        self._client = client
        self._model_id = settings.NEBIUS_REVIEW_MODEL or settings.NEBIUS_FAST_MODEL
        self._business_id = business_id

    async def review(
        self, post_text: str, style_pack: StylePack, *, owner_language: str = "en"
    ) -> list[AdvisoryFlag]:
        rules = list(style_pack.advisory_rules)
        if not rules:
            return []
        known = {r.slug for r in rules}
        prompt = style_pack.review_prompt.render(
            post_text=post_text, advisory_rules=rules, owner_language=owner_language
        )
        response = await self._client.complete(
            messages=[{"role": "user", "content": prompt}],
            response_schema=ReviewResponse,
            model_id=self._model_id,
            purpose=LLM_REVIEW_PURPOSE,
            business_id=self._business_id,
        )
        flags: list[AdvisoryFlag] = []
        seen: set[str] = set()
        for entry in response.parsed.flags:
            if not entry.flagged or entry.rule not in known or entry.rule in seen:
                continue
            seen.add(entry.rule)
            flags.append(
                AdvisoryFlag(rule=entry.rule, reason=entry.reason.strip() or GENERIC_REASON)
            )
        return flags


__all__ = [
    "GENERIC_REASON",
    "LLM_REVIEW_PURPOSE",
    "NebiusLLMReviewer",
    "ReviewFlagEntry",
    "ReviewResponse",
]
