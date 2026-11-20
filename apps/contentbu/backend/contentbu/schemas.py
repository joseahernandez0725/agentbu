"""ContentBu's request and response shapes, and the generator's internal types. (Moved from ``agentbu.schemas`` by the
lean-base spec. The class names did not change, so the OpenAPI component names and the route snapshot did not change.)

The shared shapes (business, profile, capture, call log, ``RetainedClaim``) stay in the base and are imported from there.
"""

from __future__ import annotations

from typing import Any, Literal, Self
from uuid import UUID

import datetime as dt

from pydantic import ConfigDict, Field, computed_field, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from agentbu.schemas import ApiModel, CaptureOut, OwnerLanguage, SourceLinkOut, photo_path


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


class OwnerEditMemory(ApiModel):
    previous_text: str
    new_text: str
    language: str = "en"


class GenerationMemory(ApiModel):
    """Per-business memory handed to the generator."""

    owner_edits: list[OwnerEditMemory] = Field(default_factory=list)
    rejected_ideas: list[str] = Field(default_factory=list)
