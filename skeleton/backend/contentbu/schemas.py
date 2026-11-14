"""Pydantic v2 API schemas and internal pipeline types.

Schemas are independent of the ORM: nothing here imports ``contentbu.models``.
``from_attributes`` lets callers convert ORM rows with ``Schema.model_validate(row)``
without the schema depending on the ORM classes.

All schemas share :class:`ApiModel`, which pins a single snake_case
``alias_generator`` and ``populate_by_name``. Serializing (with or without
``by_alias``) and validating again yields an equal object (Property 7).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_snake

from contentbu.timeutil import DEFAULT_TIMEZONE, validate_timezone

IdeaStatus = Literal["new", "used", "rejected"]
TITLE_MAX_LENGTH = 80


def clip_title(text: str, max_length: int = TITLE_MAX_LENGTH) -> str:
    """Strip ``text`` and shorten it to at most ``max_length`` characters.

    A long title is cut at the last word boundary and ends with an ellipsis; a single
    unbroken word is cut hard. The result never exceeds ``max_length``.
    """
    flat = " ".join(text.split())
    if len(flat) <= max_length:
        return flat
    cut = flat[: max_length - 1]
    head, sep, _tail = cut.rpartition(" ")
    base = head if sep and head else cut
    return base.rstrip(" ,;:.-") + "…"


PostStatus = Literal["draft", "approved", "posted"]


class ApiModel(BaseModel):
    """Shared base config: snake_case aliases, ORM-attribute conversion."""

    model_config = ConfigDict(
        alias_generator=to_snake,
        populate_by_name=True,
        from_attributes=True,
    )


# ---------------------------------------------------------------------------
# Business and profile
# ---------------------------------------------------------------------------


class BusinessOut(ApiModel):
    id: UUID
    style_pack: str
    created_at: dt.datetime


class ProfileFields(ApiModel):
    """Reusable profile field shapes (shared with the future seed-file schema)."""

    name: str = Field(min_length=1)
    description: str | None = None
    audience: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    trusted_sources: list[str] = Field(default_factory=list)
    voice_samples: list[str] = Field(default_factory=list)
    hard_rules: list[str] = Field(default_factory=list)
    # IANA zone used to tell the models what "today" is (capture spec, Requirement 12).
    timezone: str = DEFAULT_TIMEZONE

    @field_validator("timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        return validate_timezone(value)


class UpdateProfileIn(ProfileFields):
    """Body of ``PUT /businesses/{id}/profile``."""


class BusinessProfileOut(ProfileFields):
    id: UUID
    business_id: UUID
    created_at: dt.datetime
    updated_at: dt.datetime


# ---------------------------------------------------------------------------
# Captures and ideas
# ---------------------------------------------------------------------------


class SourceLinkIn(ApiModel):
    """A source link sent by a client. The URL scheme is validated by the service, not echoed."""

    url: str = Field(min_length=1, max_length=2048)
    title: str = Field(default="", max_length=300)


class CaptureSubmitIn(ApiModel):
    """Body of ``POST /businesses/{id}/captures`` (the PWA, always the ``manual`` channel).

    There is no ``source_type`` here: the token's label decides the channel. The content
    size cap is configuration (``CAPTURE_MAX_CONTENT_CHARS``) and is enforced by the service.
    """

    content: str = Field(min_length=1)
    owner_override: bool = False
    source_url: str = Field(default="", max_length=2048)
    source_title: str = Field(default="", max_length=300)
    sources: list[SourceLinkIn] = Field(default_factory=list, max_length=100)


class AddSourcesIn(ApiModel):
    """Body of ``POST /businesses/{id}/captures/{capture_id}/sources``."""

    sources: list[SourceLinkIn] = Field(min_length=1, max_length=100)


class SourceLinkOut(ApiModel):
    url: str
    title: str = ""


class CaptureOut(ApiModel):
    id: UUID
    business_id: UUID
    source_type: str
    content: str
    classification: str
    created_at: dt.datetime
    # Origin (capture spec). Always set for stored captures; defaults keep older callers valid.
    source_url: str = ""
    source_title: str = ""
    origin_app: str = ""
    captured_at: dt.datetime | None = None
    sources: list[SourceLinkOut] = Field(default_factory=list)
    verified: bool = True


class IdeaOut(ApiModel):
    """An idea with its origin: the captures it was derived from."""

    id: UUID
    business_id: UUID
    status: IdeaStatus
    title: str
    summary: str = ""
    captures: list[CaptureOut] = Field(default_factory=list)
    created_at: dt.datetime
    updated_at: dt.datetime


class CaptureSubmitOut(ApiModel):
    """Either a personal-discard result or the idea created from the capture."""

    discarded_count: int | None = Field(default=None, ge=0)
    override_available: bool | None = None
    idea: IdeaOut | None = None

    @model_validator(mode="after")
    def _exactly_one_outcome(self) -> Self:
        discarded = self.discarded_count is not None
        if discarded == (self.idea is not None):
            raise ValueError("provide either discarded_count or idea, not both/neither")
        if discarded and self.override_available is None:
            raise ValueError("override_available is required with discarded_count")
        if self.idea is not None and (
            self.discarded_count is not None or self.override_available is not None
        ):
            raise ValueError("idea result must not carry discard fields")
        return self


# ---------------------------------------------------------------------------
# Content posts
# ---------------------------------------------------------------------------


class FailedCheckOut(ApiModel):
    """One failed deterministic check. ``check`` is an internal slug: clients must not show it."""

    check: str
    reason: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class ClaimSourceOut(ApiModel):
    """Where a claim comes from: the origin of its capture (no extra request per claim)."""

    id: UUID
    source_type: str
    source_url: str = ""
    source_title: str = ""
    origin_app: str = ""
    captured_at: dt.datetime | None = None
    sources: list[SourceLinkOut] = Field(default_factory=list)
    verified: bool = True


class ClaimOut(ApiModel):
    id: UUID
    text: str
    source_capture_id: UUID
    source: ClaimSourceOut | None = None


class AdvisoryFlagOut(ApiModel):
    id: UUID
    rule: str
    reason: str


class ContentPostOut(ApiModel):
    id: UUID
    business_id: UUID
    idea_id: UUID
    post_text: str
    network: str
    status: PostStatus
    deterministic_compliant: bool
    non_compliance_reason: str | None = None
    failed_checks: list[FailedCheckOut] = Field(default_factory=list)
    claims: list[ClaimOut] = Field(default_factory=list)
    advisory_flags: list[AdvisoryFlagOut] = Field(default_factory=list)
    created_at: dt.datetime
    updated_at: dt.datetime


class DroppedClaimOut(ApiModel):
    """A generated claim removed because its source did not resolve (Req 8.4)."""

    text: str
    source_capture_id: str
    reason: str


class GeneratedPostOut(ContentPostOut):
    """``ContentPostOut`` plus the claims dropped during generation (Req 8.4, 8.6)."""

    dropped_claims: list[DroppedClaimOut] = Field(default_factory=list)


class DiscardedCountOut(ApiModel):
    discarded_count: int = Field(ge=0)


class NetworkOut(ApiModel):
    """A network of the business's style pack."""

    slug: str
    display_name: str
    max_length: int = Field(gt=0)


class GeneratePostIn(ApiModel):
    network: str = Field(min_length=1)


class EditPostIn(ApiModel):
    post_text: str = Field(min_length=1)


class NebiusCallLogOut(ApiModel):
    id: UUID
    business_id: UUID
    model_id: str
    input_tokens: int
    output_tokens: int
    estimated_cost: Decimal
    latency_ms: int
    purpose: str
    created_at: dt.datetime


# ---------------------------------------------------------------------------
# Internal pipeline types
# ---------------------------------------------------------------------------


class RawClaim(ApiModel):
    """A claim as returned by the model; the source id is unvalidated text."""

    text: str
    source_capture_id: str


class RawPost(ApiModel):
    """Generator output before claim resolution and rule checks."""

    post_text: str
    claims: list[RawClaim] = Field(default_factory=list)


class RetainedClaim(ApiModel):
    """A claim whose source resolved to a real capture."""

    text: str
    source_capture_id: UUID
    # False when the cited capture has no source: its numbers do not count as covered.
    verified: bool = True


class OwnerEditMemory(ApiModel):
    previous_text: str
    new_text: str


class GenerationMemory(ApiModel):
    """Per-business memory handed to the generator."""

    owner_edits: list[OwnerEditMemory] = Field(default_factory=list)
    rejected_ideas: list[str] = Field(default_factory=list)


__all__ = [
    "AdvisoryFlagOut",
    "ApiModel",
    "BusinessOut",
    "BusinessProfileOut",
    "AddSourcesIn",
    "CaptureOut",
    "SourceLinkIn",
    "CaptureSubmitIn",
    "CaptureSubmitOut",
    "ClaimOut",
    "ClaimSourceOut",
    "SourceLinkOut",
    "ContentPostOut",
    "DiscardedCountOut",
    "DroppedClaimOut",
    "EditPostIn",
    "FailedCheckOut",
    "GeneratePostIn",
    "GeneratedPostOut",
    "GenerationMemory",
    "IdeaOut",
    "IdeaStatus",
    "TITLE_MAX_LENGTH",
    "clip_title",
    "NebiusCallLogOut",
    "NetworkOut",
    "OwnerEditMemory",
    "PostStatus",
    "ProfileFields",
    "RawClaim",
    "RawPost",
    "RetainedClaim",
    "UpdateProfileIn",
]
