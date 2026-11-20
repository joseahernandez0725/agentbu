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
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator
from pydantic.alias_generators import to_snake

from agentbu.timeutil import DEFAULT_TIMEZONE, validate_timezone

OwnerLanguage = Literal["en", "es"]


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
# Captures
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Counters and the call log
# ---------------------------------------------------------------------------


class DiscardedCountOut(ApiModel):
    discarded_count: int = Field(ge=0)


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
# What every check reads
# ---------------------------------------------------------------------------


class RetainedClaim(ApiModel):
    """A claim whose source resolved to a real capture."""

    text: str
    source_capture_id: UUID
    # False when the cited capture has no source: its numbers do not count as covered.
    verified: bool = True
    # True when the cited capture is the owner's own material (a photo, or a note with no source link): only such a
    # capture can support a sentence that speaks as the owner. Legacy callers with no trust data keep True.
    own_material: bool = True


__all__ = [
    "ApiModel",
    "BusinessOut",
    "BusinessProfileOut",
    "CaptureOut",
    "SourceLinkOut",
    "DiscardedCountOut",
    "NebiusCallLogOut",
    "OwnerLanguage",
    "ProfileFields",
    "RetainedClaim",
    "UpdateProfileIn",
    "photo_path",
]
