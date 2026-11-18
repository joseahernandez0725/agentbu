"""Pydantic v2 API schemas and internal pipeline types.

Schemas are independent of the ORM: nothing here imports ``agentbu.models``.
``from_attributes`` lets callers convert ORM rows with ``Schema.model_validate(row)``
without the schema depending on the ORM classes.

All schemas share :class:`ApiModel`, which pins a single snake_case
``alias_generator`` and ``populate_by_name``. Serializing (with or without
``by_alias``) and validating again yields an equal object (Property 7).
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator
from pydantic.alias_generators import to_snake
from pydantic.json_schema import SkipJsonSchema

from agentbu.timeutil import DEFAULT_TIMEZONE, validate_timezone

IdeaStatus = Literal["new", "used", "rejected"]
OwnerLanguage = Literal["en", "es"]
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


_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class BusinessFacts(ApiModel):
    """The business's public contact facts. All optional, and there is deliberately no street address.

    A fact is stored stripped and is the only form of that contact detail a post may use. A blank value
    counts as absent. An unknown key (for example ``address``) is refused.
    """

    model_config = ConfigDict(extra="forbid")

    phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=200)

    @field_validator("phone", "website", "email", mode="before")
    @classmethod
    def _strip(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("phone", "website", "email")
    @classmethod
    def _single_line(cls, value: str | None) -> str | None:
        if value is not None and any(ch in value for ch in "\r\n\t"):
            raise ValueError("must be on one line")
        return value

    @field_validator("website")
    @classmethod
    def _website_has_no_spaces(cls, value: str | None) -> str | None:
        if value is not None and any(ch.isspace() for ch in value):
            raise ValueError("must not contain spaces")
        return value

    @field_validator("email")
    @classmethod
    def _email_shape(cls, value: str | None) -> str | None:
        if value is not None and not _EMAIL_RE.fullmatch(value):
            raise ValueError("must look like name@example.com")
        return value

    def as_dict(self) -> dict[str, str]:
        """The facts that are set, in a fixed order (phone, website, email)."""
        return {k: v for k in ("phone", "website", "email") if (v := getattr(self, k))}


PUBLIC_INFO_MAX_ITEMS = 20
PUBLIC_INFO_MAX_CHARS = 200


class PublicInfo(ApiModel):
    """What the owner wrote for the public: services, hours and areas, one line each.

    This is the only free text of the profile that may be said to a stranger (with the name and the contact facts). Each list is
    bounded, each item is one line, and an unknown key (for example ``address``) is refused.
    """

    model_config = ConfigDict(extra="forbid", alias_generator=to_snake, populate_by_name=True, from_attributes=True)

    services: list[str] = Field(default_factory=list, max_length=PUBLIC_INFO_MAX_ITEMS)
    hours: list[str] = Field(default_factory=list, max_length=PUBLIC_INFO_MAX_ITEMS)
    areas: list[str] = Field(default_factory=list, max_length=PUBLIC_INFO_MAX_ITEMS)

    @field_validator("services", "hours", "areas", mode="before")
    @classmethod
    def _strip_and_drop_blanks(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [v.strip() if isinstance(v, str) else v for v in value if not (isinstance(v, str) and not v.strip())]
        return value

    @field_validator("services", "hours", "areas")
    @classmethod
    def _one_short_line_each(cls, value: list[str]) -> list[str]:
        for item in value:
            if len(item) > PUBLIC_INFO_MAX_CHARS:
                raise ValueError(f"each line must be at most {PUBLIC_INFO_MAX_CHARS} characters")
            if any(ch in item for ch in "\r\n\t"):
                raise ValueError("each line must be on one line")
        return value

    def as_dict(self) -> dict[str, list[str]]:
        """The lists that are not empty, in a fixed order (services, hours, areas)."""
        return {k: list(v) for k in ("services", "hours", "areas") if (v := getattr(self, k))}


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
    # Business data the industry's rules need (for example a license number). The style pack declares which
    # fields it needs; the profile only carries strings.
    rule_data: dict[str, str] = Field(default_factory=dict)
    # Language of the owner's UI and of the advice written for the owner.
    owner_language: OwnerLanguage = "en"
    # Public contact facts a post may use, exactly as stored (phone, website, email; no street address).
    business_facts: BusinessFacts = Field(default_factory=BusinessFacts)
    # The languages new posts are written in unless a request names others, in order. Empty means every
    # language the style pack supports.
    default_languages: list[str] = Field(default_factory=list, max_length=8)
    # What the owner wrote for the public. ``None`` (absent) means "leave it as it is": a client that does not know the field,
    # such as an older app, never erases it. The response always carries it (see BusinessProfileOut).
    public_info: PublicInfo | None = None

    @field_validator("timezone")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        return validate_timezone(value)


class UpdateProfileIn(ProfileFields):
    """Body of ``PUT /businesses/{id}/profile``."""


class BusinessProfileOut(ProfileFields):
    public_info: PublicInfo = Field(default_factory=PublicInfo)
    id: UUID

    @field_validator("public_info", mode="before")
    @classmethod
    def _absent_is_empty(cls, value: Any) -> Any:
        """A stored profile always has it; a value built from input that left it out shows it empty."""
        return {} if value is None else value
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


class ExtensionCaptureIn(ApiModel):
    """Body of ``POST /api/extension/captures`` (the ``extension`` token's channel).

    Like :class:`CaptureSubmitIn`, but there is no ``owner_override``: an unknown field is a 422
    (never echoed), because only the manual channel may override a discard (hybrid-capture, Question 2).
    ``source_type`` is fixed by the token's label, never by the client.
    """

    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1)
    source_url: str = Field(default="", max_length=2048)
    source_title: str = Field(default="", max_length=300)
    sources: list[SourceLinkIn] = Field(default_factory=list, max_length=100)
    origin_app: str = Field(default="", max_length=100)


class AddSourcesIn(ApiModel):
    """Body of ``POST /businesses/{id}/captures/{capture_id}/sources``."""

    sources: list[SourceLinkIn] = Field(min_length=1, max_length=100)


class SourceLinkOut(ApiModel):
    url: str
    title: str = ""


def photo_path(business_id: UUID, capture_id: UUID) -> str:
    """The photo's address, relative to the API base. The one definition."""
    return f"/businesses/{business_id}/captures/{capture_id}/photo"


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
    # Media. ``media_type`` is "" for text and "photo" for a photo capture.
    media_type: str = ""
    owner_note: str = ""
    photo_description: str = ""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def photo_url(self) -> str | None:
        """Where the photo is read (relative to the API base); the bytes are never part of this schema."""
        return photo_path(self.business_id, self.id) if self.media_type == "photo" else None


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
    # language -> text, in the pack's language order. ``post_text`` is the first one.
    texts: dict[str, str] = Field(default_factory=dict)
    network: str
    status: PostStatus
    deterministic_compliant: bool
    non_compliance_reason: str | None = None
    failed_checks: list[FailedCheckOut] = Field(default_factory=list)
    claims: list[ClaimOut] = Field(default_factory=list)
    advisory_flags: list[AdvisoryFlagOut] = Field(default_factory=list)
    # The photo capture of the post (fixed at generation), None for a text post.
    photo_capture_id: UUID | None = None
    # Set when the owner marks the post posted: the date, and the public link they pasted (optional).
    posted_at: dt.datetime | None = None
    posted_url: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def photo_url(self) -> str | None:
        return (
            photo_path(self.business_id, self.photo_capture_id)
            if self.photo_capture_id is not None
            else None
        )

    @field_validator("texts", mode="before")
    @classmethod
    def _texts_from_array(cls, value: Any) -> Any:
        """The database stores an array of ``{"language", "text"}`` (order matters); the API shows a dict."""
        if value is None:
            return {}
        if isinstance(value, list):
            return {item["language"]: item["text"] for item in value}
        return value

    @model_validator(mode="after")
    def _texts_default_to_post_text(self) -> Self:
        if not self.texts:
            self.texts = {"en": self.post_text}
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def caption(self) -> str:
        """The text the post publishes: every language's text, in order, with a blank line between."""
        return "\n\n".join(self.texts.values())


class DroppedClaimOut(ApiModel):
    """A generated claim removed because its source did not resolve (Req 8.4)."""

    text: str
    source_capture_id: str
    reason: str
    # Stable machine-readable reason (``unresolved_source`` or ``search_query``) for clients to translate.
    code: str = ""


class GeneratedPostOut(ContentPostOut):
    """``ContentPostOut`` plus the claims dropped during generation (Req 8.4, 8.6).

    ``demo`` is true when the post was **not** generated for this request: a demo business, asked without the judges' code, shows
    a post generated earlier and spends no Nebius call (lean-base spec).
    """

    demo: bool = False

    dropped_claims: list[DroppedClaimOut] = Field(default_factory=list)


class DiscardedCountOut(ApiModel):
    discarded_count: int = Field(ge=0)


class NetworkOut(ApiModel):
    """A network of the business's style pack."""

    slug: str
    display_name: str
    max_length: int = Field(gt=0)
    # Publishing data of the pack: where the owner posts, the query parameter that takes prefilled text
    # (empty: the network documents none) and the domains a public post link may be on.
    open_url: str = ""
    text_param: str = ""
    post_domains: list[str] = Field(default_factory=list)


class MeOut(ApiModel):
    """``GET /api/me``: which business a ``pwa`` token belongs to. Nothing else."""

    id: UUID
    name: str
    industry: str


class DemoBusinessOut(ApiModel):
    """``GET /api/demo-businesses``: a business the deployment declares as a public demo. Id and name only."""

    id: UUID
    name: str


class AppSetupOut(ApiModel):
    """What the PWA needs to configure itself for a business's industry. No profile content."""

    # The business's name, so a device can label a business it only knows by id (the default, a migrated token).
    business_name: str = ""
    industry: str
    capture_inputs: list[str]
    # Languages the pack supports, and the business's default for a new post (always a subset, in order).
    languages: list[str]
    default_languages: list[str]
    owner_language: OwnerLanguage
    networks: list[NetworkOut]


class GeneratePostIn(ApiModel):
    network: str = Field(min_length=1)
    # Languages for this post, in order. Absent: the business's default applies.
    languages: list[str] | None = Field(default=None, max_length=8)


class AttachResearchIn(ApiModel):
    """Body of ``POST .../ideas/{id}/captures``: the capture to add to the idea as research."""

    model_config = ConfigDict(extra="forbid")

    capture_id: UUID


class MarkPostedIn(ApiModel):
    """Optional body of ``POST .../posts/{id}/post``: the public link of the published post (blank or absent: none)."""

    model_config = ConfigDict(extra="forbid")

    url: str | None = Field(default=None, max_length=4096)


class EditPostIn(ApiModel):
    """Body of ``PUT .../posts/{id}``: exactly one of ``post_text`` (the first language, as before) or
    ``texts`` (a subset of the pack's languages)."""

    post_text: str | None = Field(default=None, min_length=1)
    texts: dict[str, str] | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.post_text is None) == (self.texts is None):
            raise ValueError("provide exactly one of post_text or texts")
        if self.texts is not None and (
            not self.texts or any(not t.strip() for t in self.texts.values())
        ):
            raise ValueError("texts must be non-empty")
        return self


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

    # A single-language pack returns ``post_text`` (the schema sent to the model is unchanged); a
    # multi-language pack returns ``texts`` (language -> text) under its own schema.
    post_text: str = ""
    texts: SkipJsonSchema[dict[str, str]] = Field(default_factory=dict)
    claims: list[RawClaim] = Field(default_factory=list)


class RetainedClaim(ApiModel):
    """A claim whose source resolved to a real capture."""

    text: str
    source_capture_id: UUID
    # False when the cited capture has no source: its numbers do not count as covered.
    verified: bool = True
    # True when the cited capture is the owner's own material (a photo, or a note with no source link): only such a
    # capture can support a sentence that speaks as the owner. Legacy callers with no trust data keep True.
    own_material: bool = True


class OwnerEditMemory(ApiModel):
    previous_text: str
    new_text: str
    language: str = "en"


class GenerationMemory(ApiModel):
    """Per-business memory handed to the generator."""

    owner_edits: list[OwnerEditMemory] = Field(default_factory=list)
    rejected_ideas: list[str] = Field(default_factory=list)


__all__ = [
    "AdvisoryFlagOut",
    "ApiModel",
    "AppSetupOut",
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
    "OwnerLanguage",
    "PostStatus",
    "ProfileFields",
    "RawClaim",
    "RawPost",
    "RetainedClaim",
    "UpdateProfileIn",
]
