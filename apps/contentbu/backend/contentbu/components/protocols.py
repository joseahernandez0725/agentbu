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

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator

from agentbu.schemas import BusinessProfileOut, CaptureOut
from contentbu.schemas import (
    GenerationMemory,
    IdeaOut,
    RawPost,
    clip_title,
)
from agentbu.style.types import Network
from contentbu.pack import StylePack


class Classification(StrEnum):
    """Outcome of classifying a capture. ``personal`` is never persisted."""

    BUSINESS_RELEVANT = "business_relevant"
    PERSONAL = "personal"


@dataclass(frozen=True, slots=True)
class BusinessContext:
    """Topics, audience and the owner's language from the profile. Never the full profile."""

    topics: tuple[str, ...] = ()
    audience: tuple[str, ...] = ()
    # The language the owner reads (``en`` or ``es``): idea titles and summaries are written in it.
    owner_language: str = "en"

    @classmethod
    def from_profile(cls, profile: BusinessProfileOut) -> BusinessContext:
        return cls(
            topics=tuple(profile.topics),
            audience=tuple(profile.audience),
            owner_language=profile.owner_language,
        )


class IdeaConcept(BaseModel):
    """A generated idea: a short title (at most 80 characters) and a separate summary.

    A longer title is shortened on construction, so no generator, real or fake, can
    hand the pipeline a title the ``ideas.title`` column would reject.
    """

    model_config = ConfigDict(frozen=True)

    title: str = Field(min_length=1)
    summary: str = ""

    @field_validator("title", mode="before")
    @classmethod
    def _clip(cls, value: object) -> object:
        return clip_title(value) if isinstance(value, str) else value

    @field_validator("summary", mode="after")
    @classmethod
    def _strip_summary(cls, value: str) -> str:
        return value.strip()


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
        *,
        languages: Sequence[str] | None = None,
    ) -> RawPost: ...


@runtime_checkable
class LLMReviewer(Protocol):
    async def review(
        self, post_text: str, style_pack: StylePack, *, owner_language: str = "en"
    ) -> list[AdvisoryFlag]: ...


@runtime_checkable
class IdeaGenerator(Protocol):
    async def generate(
        self,
        capture: CaptureOut,
        context: BusinessContext,
        *,
        kind: str = "research",
        avoid_numbers: Sequence[str] = (),
    ) -> IdeaConcept:
        """Propose one idea.

        ``kind`` is ``"search_query"`` for a capture that is only a query (a topic: say what
        to research, state no facts), ``"photo"`` for a photo capture (its content holds the owner's
        note and what the photo shows) or ``"research"``. A pack that does not handle ``"photo"`` just
        sees a string. ``avoid_numbers`` lists numbers a
        previous attempt invented; the idea must not contain them.
        """
        ...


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
