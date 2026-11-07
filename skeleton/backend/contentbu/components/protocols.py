"""Domain component protocols and the plain types they exchange.

Design choice (consistent across all protocols): components receive and return
ORM-free Pydantic/dataclass types only. Inputs reuse the API schemas
(``IdeaOut``, ``CaptureOut``, ``BusinessProfileOut``) which are built from ORM
rows with ``Schema.model_validate(row)`` by the service layer. Components never
see ORM models or a DB session; this keeps fakes trivial and the privacy
boundary testable without I/O.

Implementations: fakes (task 5.3) and Nebius-backed classes (tasks 5.4-5.6).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from contentbu.schemas import (
    BusinessProfileOut,
    CaptureOut,
    GenerationMemory,
    IdeaOut,
    RawPost,
)
from contentbu.style.types import Network, StylePack


class Classification(StrEnum):
    """Outcome of classifying a capture. ``personal`` is never persisted."""

    BUSINESS_RELEVANT = "business_relevant"
    PERSONAL = "personal"


@dataclass(frozen=True, slots=True)
class BusinessContext:
    """Topics and audience from the profile. Never the full profile."""

    topics: tuple[str, ...] = ()
    audience: tuple[str, ...] = ()

    @classmethod
    def from_profile(cls, profile: BusinessProfileOut) -> BusinessContext:
        return cls(topics=tuple(profile.topics), audience=tuple(profile.audience))


class IdeaConcept(BaseModel):
    """A generated idea concept (becomes ``ideas.concept``)."""

    model_config = ConfigDict(frozen=True)

    concept: str = Field(min_length=1)


class AdvisoryFlag(BaseModel):
    """Advisory review flag; maps 1:1 to persisted ``advisory_flags`` (rule, reason)."""

    model_config = ConfigDict(frozen=True)

    rule: str = Field(min_length=1)
    reason: str = Field(min_length=1)


@runtime_checkable
class Classifier(Protocol):
    async def classify(self, content: str, business_context: BusinessContext) -> Classification: ...


@runtime_checkable
class Generator(Protocol):
    async def generate(
        self,
        idea: IdeaOut,
        captures: list[CaptureOut],
        profile: BusinessProfileOut,
        memory: GenerationMemory,
        network: Network,
        style_pack: StylePack,
    ) -> RawPost: ...


@runtime_checkable
class LLMReviewer(Protocol):
    async def review(self, post_text: str, style_pack: StylePack) -> list[AdvisoryFlag]: ...


@runtime_checkable
class IdeaGenerator(Protocol):
    async def generate(self, capture: CaptureOut, context: BusinessContext) -> IdeaConcept: ...


__all__ = [
    "AdvisoryFlag",
    "BusinessContext",
    "Classification",
    "Classifier",
    "Generator",
    "IdeaConcept",
    "IdeaGenerator",
    "LLMReviewer",
]
