"""Deterministic fakes for ContentBu's components: classifier, generator, photo describer, idea generator, reviewer.

The scripted-fake machinery and ``FakeNebiusClient`` are in ``agentbu.components.fakes``.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from agentbu.components.fakes import UNSET, ScriptedFake
from agentbu.schemas import BusinessProfileOut, CaptureOut
from contentbu.schemas import (
    GenerationMemory,
    IdeaOut,
    RawClaim,
    RawPost,
)
from agentbu.style.types import Network
from contentbu.components.protocols import (
    AdvisoryFlag,
    BusinessContext,
    Classification,
    IdeaConcept,
)
from contentbu.pack import StylePack

class FakeClassifier(ScriptedFake):
    """Classifier returning scripted ``Classification`` values.

    ``contents`` is the spy: every content string the classifier saw, in order
    (empty when the classifier was skipped, e.g. under ``owner_override``).
    """

    _label = "FakeClassifier"

    def __init__(
        self,
        script: Iterable[Classification | Exception | Callable[..., Classification]] = (),
        *,
        default: Classification | Callable[..., Classification] = UNSET,
    ) -> None:
        super().__init__(script, default=default)
        self.contents: list[str] = []
        self.contexts: list[BusinessContext] = []

    async def classify(self, content: str, business_context: BusinessContext) -> Classification:
        self.contents.append(content)
        self.contexts.append(business_context)
        return self._next(content, business_context)


@dataclass(frozen=True, slots=True)
class GenerateCall:
    """Payload received by ``FakeGenerator.generate`` (spy record, Property 8)."""

    idea: IdeaOut
    captures: list[CaptureOut]
    profile: BusinessProfileOut
    memory: GenerationMemory
    network: Network
    style_pack: StylePack
    # The languages the post was requested in (``None`` when the caller named none).
    languages: tuple[str, ...] | None = None


class FakeGenerator(ScriptedFake):
    """Generator returning scripted ``RawPost`` values.

    Steps may be ``RawPost`` (possibly with malformed or unknown-UUID
    ``source_capture_id`` strings), an exception, or a callable taking the
    ``generate`` arguments (as keywords) and returning a ``RawPost``.
    """

    _label = "FakeGenerator"

    def __init__(
        self,
        script: Iterable[RawPost | Exception | Callable[..., RawPost]] = (),
        *,
        default: RawPost | Callable[..., RawPost] = UNSET,
    ) -> None:
        super().__init__(script, default=default)
        self.calls: list[GenerateCall] = []

    @classmethod
    def with_sources(
        cls,
        post_text: str,
        source_capture_ids: Iterable[str | UUID],
        *,
        texts: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> FakeGenerator:
        """One reusable canned post with one claim per given source id (strings kept verbatim)."""
        post = canned_post(post_text, source_capture_ids, texts)
        return cls(default=post, **kwargs)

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
    ) -> RawPost:
        self.calls.append(
            GenerateCall(
                idea, captures, profile, memory, network, style_pack,
                tuple(languages) if languages is not None else None,
            )
        )
        return self._next(
            idea=idea,
            captures=captures,
            profile=profile,
            memory=memory,
            network=network,
            style_pack=style_pack,
        )


def canned_post(
    post_text: str,
    source_capture_ids: Iterable[str | UUID] = (),
    texts: dict[str, str] | None = None,
) -> RawPost:
    """Build a ``RawPost`` with one claim per source id (``str()`` of each; may be malformed).

    ``texts`` (language -> text) makes it a multi-language post; ``post_text`` is then usually the first one.
    """
    return RawPost(
        post_text=post_text,
        texts=dict(texts or {}),
        claims=[
            RawClaim(text=f"claim {i}", source_capture_id=str(sid))
            for i, sid in enumerate(source_capture_ids)
        ],
    )


class FakePhotoDescriber(ScriptedFake):
    """PhotoDescriber returning scripted descriptions (strings), errors or callables.

    Defaults to a plain description with no digit and no capitalized word, so the honest path completes
    without a script. ``calls`` records ``(note, avoid_terms)`` per call; the photo bytes are never kept.
    """

    _label = "FakePhotoDescriber"

    def __init__(
        self,
        script: Iterable[str | Exception | Callable[..., str]] = (),
        *,
        default: str | Callable[..., str] = "A copper pipe with a new valve under a kitchen sink.",
    ) -> None:
        super().__init__(script, default=default)
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    async def describe(self, jpeg: bytes, note: str, *, avoid_terms: Sequence[str] = ()) -> str:
        self.calls.append((note, tuple(avoid_terms)))
        return self._next(jpeg, note, avoid_terms=tuple(avoid_terms))


class FakeIdeaGenerator(ScriptedFake):
    """IdeaGenerator returning scripted ``IdeaConcept`` values.

    Defaults to a deterministic title and summary so the business-relevant branch
    completes without any script.
    """

    _label = "FakeIdeaGenerator"

    def __init__(
        self,
        script: Iterable[IdeaConcept | Exception | Callable[..., IdeaConcept]] = (),
        *,
        default: IdeaConcept | Callable[..., IdeaConcept] = IdeaConcept(
            title="Canned idea", summary="Canned summary"
        ),
    ) -> None:
        super().__init__(script, default=default)
        self.calls: list[tuple[CaptureOut, BusinessContext]] = []
        # Spies for the keywords: (kind, avoid_numbers) per call.
        self.requests: list[tuple[str, tuple[str, ...]]] = []

    async def generate(
        self,
        capture: CaptureOut,
        context: BusinessContext,
        *,
        kind: str = "research",
        avoid_numbers: Sequence[str] = (),
    ) -> IdeaConcept:
        self.calls.append((capture, context))
        self.requests.append((kind, tuple(avoid_numbers)))
        return self._next(capture, context)


class FakeLLMReviewer(ScriptedFake):
    """LLMReviewer returning scripted lists of ``AdvisoryFlag``.

    Defaults to no flags. ``FakeLLMReviewer.flag_every_post()`` flags every
    post (Property 9).
    """

    _label = "FakeLLMReviewer"

    def __init__(
        self,
        script: Iterable[list[AdvisoryFlag] | Exception | Callable[..., list[AdvisoryFlag]]] = (),
        *,
        default: list[AdvisoryFlag] | Callable[..., list[AdvisoryFlag]] = UNSET,
    ) -> None:
        super().__init__(script, default=[] if default is UNSET else default)
        self.calls: list[tuple[str, StylePack]] = []

    @classmethod
    def flag_every_post(
        cls, rule: str = "advisory-rule", reason: str = "Flagged by FakeLLMReviewer"
    ) -> FakeLLMReviewer:
        return cls(default=[AdvisoryFlag(rule=rule, reason=reason)])

    async def review(
        self, post_text: str, style_pack: StylePack, *, owner_language: str = "en"
    ) -> list[AdvisoryFlag]:
        self.calls.append((post_text, style_pack))
        return list(self._next(post_text, style_pack))


__all__ = [
    "FakeClassifier",
    "FakeGenerator",
    "FakeIdeaGenerator",
    "FakeLLMReviewer",
    "FakePhotoDescriber",
    "GenerateCall",
    "canned_post",
]
