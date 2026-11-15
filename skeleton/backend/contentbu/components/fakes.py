"""Deterministic, scriptable fakes for the domain components (task 5.3).

No network, no I/O, no Nebius. Each fake:

* satisfies its Protocol from ``protocols.py`` (``isinstance`` works),
* is driven by a **script**: a list of steps consumed in call order, where a
  step is a plain value, an ``Exception`` (raised), or a callable receiving the
  call arguments and returning a value (or raising),
* optionally has a ``default`` used once the script runs out (a callable
  default is invoked like a step); with no default, an exhausted script raises
  ``FakeScriptExhaustedError`` with a clear message,
* records every call as a spy (``calls``).

Used by property tests 1, 2, 8, 9, 10 and the service tests.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ValidationError

from contentbu.components.nebius import (
    ChatMessage,
    NebiusAPIError,
    NebiusParseError,
    NebiusResponse,
    NebiusTimeoutError,
    ResponseSchema,
)
from contentbu.components.protocols import (
    AdvisoryFlag,
    BusinessContext,
    Classification,
    IdeaConcept,
)
from contentbu.schemas import (
    BusinessProfileOut,
    CaptureOut,
    GenerationMemory,
    IdeaOut,
    RawClaim,
    RawPost,
)
from contentbu.style.types import Network, StylePack

_UNSET: Any = object()


class FakeScriptExhaustedError(AssertionError):
    """A fake was called more times than its script allows (and has no default)."""


class _Scripted:
    """Shared script/default/spy machinery."""

    _label = "fake"

    def __init__(self, script: Iterable[Any] = (), *, default: Any = _UNSET) -> None:
        self._script: deque[Any] = deque(script)
        self._default = default
        self.call_count = 0

    def push(self, *steps: Any) -> None:
        """Append steps to the end of the script."""
        self._script.extend(steps)

    @property
    def remaining(self) -> int:
        return len(self._script)

    def _next(self, *args: Any, **kwargs: Any) -> Any:
        self.call_count += 1
        if self._script:
            step = self._script.popleft()
        elif self._default is not _UNSET:
            step = self._default
        else:
            raise FakeScriptExhaustedError(
                f"{self._label}: call #{self.call_count} but the script is exhausted "
                "and no default was configured"
            )
        if isinstance(step, BaseException):
            raise step
        if callable(step) and not isinstance(step, type):
            return step(*args, **kwargs)
        return step


class FakeClassifier(_Scripted):
    """Classifier returning scripted ``Classification`` values.

    ``contents`` is the spy: every content string the classifier saw, in order
    (empty when the classifier was skipped, e.g. under ``owner_override``).
    """

    _label = "FakeClassifier"

    def __init__(
        self,
        script: Iterable[Classification | Exception | Callable[..., Classification]] = (),
        *,
        default: Classification | Callable[..., Classification] = _UNSET,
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


class FakeGenerator(_Scripted):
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
        default: RawPost | Callable[..., RawPost] = _UNSET,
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


class FakePhotoDescriber(_Scripted):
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


class FakeIdeaGenerator(_Scripted):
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


class FakeLLMReviewer(_Scripted):
    """LLMReviewer returning scripted lists of ``AdvisoryFlag``.

    Defaults to no flags. ``FakeLLMReviewer.flag_every_post()`` flags every
    post (Property 9).
    """

    _label = "FakeLLMReviewer"

    def __init__(
        self,
        script: Iterable[list[AdvisoryFlag] | Exception | Callable[..., list[AdvisoryFlag]]] = (),
        *,
        default: list[AdvisoryFlag] | Callable[..., list[AdvisoryFlag]] = _UNSET,
    ) -> None:
        super().__init__(script, default=[] if default is _UNSET else default)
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


@dataclass(frozen=True, slots=True)
class CompleteCall:
    """One recorded ``FakeNebiusClient.complete`` call."""

    messages: list[ChatMessage]
    response_schema: ResponseSchema
    model_id: str
    purpose: str
    business_id: UUID


class FakeNebiusClient(_Scripted):
    """Stand-in for ``NebiusClient`` with the same ``complete(...)`` signature.

    Script steps:

    * ``NebiusResponse`` - returned as is,
    * ``dict`` / ``BaseModel`` - canned parsed content; wrapped into a
      ``NebiusResponse`` (a dict is validated into ``response_schema`` when that
      is a Pydantic class, failing with ``NebiusParseError`` like the real one),
    * an exception (``NebiusTimeoutError`` / ``NebiusParseError`` /
      ``NebiusAPIError`` / any) - raised,
    * a callable receiving the ``complete`` keywords and returning one of the above.
    """

    _label = "FakeNebiusClient"

    def __init__(
        self,
        script: Iterable[Any] = (),
        *,
        default: Any = _UNSET,
        input_tokens: int = 10,
        output_tokens: int = 5,
    ) -> None:
        super().__init__(script, default=default)
        self.calls: list[CompleteCall] = []
        self._input_tokens = input_tokens
        self._output_tokens = output_tokens

    # -- script builders ---------------------------------------------------

    @classmethod
    def failing(cls, error: Exception | None = None, times: int | None = None) -> FakeNebiusClient:
        """Always raise (or ``times`` times, after which the script is exhausted)."""
        err = error if error is not None else NebiusAPIError()
        if times is None:
            return cls(default=err)
        return cls([err] * times)

    @classmethod
    def raise_once_then(
        cls, error: Exception, parsed: Any, *, default_after: bool = True
    ) -> FakeNebiusClient:
        """Raise ``error`` on call 1, then succeed with ``parsed``.

        With ``default_after`` later calls keep succeeding; otherwise they
        hit the exhaustion error.
        """
        client = cls([error, parsed])
        if default_after:
            client._default = parsed
        return client

    @classmethod
    def timeout(cls) -> FakeNebiusClient:
        return cls.failing(NebiusTimeoutError())

    @classmethod
    def parse_error(cls) -> FakeNebiusClient:
        return cls.failing(NebiusParseError())

    @classmethod
    def api_error(cls) -> FakeNebiusClient:
        return cls.failing(NebiusAPIError())

    # -- NebiusClient-shaped API ------------------------------------------

    async def complete(
        self,
        *,
        messages: list[ChatMessage],
        response_schema: ResponseSchema,
        model_id: str,
        purpose: str,
        business_id: UUID,
    ) -> NebiusResponse:
        self.calls.append(CompleteCall(messages, response_schema, model_id, purpose, business_id))
        result = self._next(
            messages=messages,
            response_schema=response_schema,
            model_id=model_id,
            purpose=purpose,
            business_id=business_id,
        )
        if isinstance(result, NebiusResponse):
            return result
        return self._wrap(result, response_schema, model_id)

    def estimate_cost(self, model_id: str, input_tokens: int, output_tokens: int) -> Decimal:
        return Decimal(0)

    def _wrap(self, content: Any, schema: ResponseSchema, model_id: str) -> NebiusResponse:
        parsed = content
        if isinstance(content, dict) and isinstance(schema, type) and issubclass(schema, BaseModel):
            try:
                parsed = schema.model_validate(content)
            except ValidationError as exc:
                raise NebiusParseError() from exc
        raw = parsed.model_dump_json() if isinstance(parsed, BaseModel) else _dump(parsed)
        return NebiusResponse(
            parsed=parsed,
            raw_text=raw,
            model_id=model_id,
            input_tokens=self._input_tokens,
            output_tokens=self._output_tokens,
            estimated_cost=Decimal(0),
            latency_ms=0,
        )


def _dump(value: Any) -> str:
    import json

    return json.dumps(value, default=str)


__all__ = [
    "CompleteCall",
    "FakeClassifier",
    "FakeGenerator",
    "FakeIdeaGenerator",
    "FakeLLMReviewer",
    "FakeNebiusClient",
    "FakePhotoDescriber",
    "FakeScriptExhaustedError",
    "GenerateCall",
    "canned_post",
]
