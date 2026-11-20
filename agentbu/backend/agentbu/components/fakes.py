"""Deterministic, scriptable fakes: the scripted-fake base class and the fake Nebius client.

The fakes of the apps' own components live with each app.

No network, no I/O, no Nebius. Each fake:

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

from agentbu.components.nebius import (
    ChatMessage,
    NebiusAPIError,
    NebiusParseError,
    NebiusResponse,
    NebiusTimeoutError,
    ResponseSchema,
)

UNSET: Any = object()


class FakeScriptExhaustedError(AssertionError):
    """A fake was called more times than its script allows (and has no default)."""


class ScriptedFake:
    """Shared script/default/spy machinery."""

    _label = "fake"

    def __init__(self, script: Iterable[Any] = (), *, default: Any = UNSET) -> None:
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
        elif self._default is not UNSET:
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


@dataclass(frozen=True, slots=True)
class CompleteCall:
    """One recorded ``FakeNebiusClient.complete`` call."""

    messages: list[ChatMessage]
    response_schema: ResponseSchema
    model_id: str
    purpose: str
    business_id: UUID
    max_tokens: int | None = None


class FakeNebiusClient(ScriptedFake):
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
        default: Any = UNSET,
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
        max_tokens: int | None = None,
    ) -> NebiusResponse:
        self.calls.append(CompleteCall(messages, response_schema, model_id, purpose, business_id, max_tokens))
        # A step callable receives the same keywords as before; ``max_tokens`` only when a caller set it, so existing steps
        # that do not take it keep working.
        extra = {"max_tokens": max_tokens} if max_tokens is not None else {}
        result = self._next(
            messages=messages,
            response_schema=response_schema,
            model_id=model_id,
            purpose=purpose,
            business_id=business_id,
            **extra,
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


class FakeAppCheckGate:
    """Stand-in for the App Check gate of the public routes: accepts exactly the tokens it was given, refuses anything else."""

    def __init__(self, valid: Iterable[str] = ("valid-app-check-token",)) -> None:
        self._valid = set(valid)
        self.seen: list[str | None] = []

    async def verify(self, token: str | None) -> None:
        from agentbu.auth.errors import AuthenticationError

        self.seen.append(token)
        if token is None or token not in self._valid:
            raise AuthenticationError()


class FakePriceReviewer(ScriptedFake):
    """Stand-in for the model review of ``guard_answer``: steps are ``True`` (a price), ``False`` or an exception to raise.

    Records the language and business of each call, never the text (the real reviewer is not asked to keep it either).
    """

    _label = "FakePriceReviewer"

    def __init__(self, script: Iterable[Any] = (), *, default: Any = False) -> None:
        super().__init__(script, default=default)
        self.calls: list[tuple[str, UUID]] = []

    async def review(self, text: str, *, language: str, business_id: UUID) -> bool:
        self.calls.append((language, business_id))
        return bool(self._next(text, language=language, business_id=business_id))


__all__ = [
    "CompleteCall",
    "FakeAppCheckGate",
    "FakeNebiusClient",
    "FakePriceReviewer",
    "FakeScriptExhaustedError",
    "ScriptedFake",
    "UNSET",
]
