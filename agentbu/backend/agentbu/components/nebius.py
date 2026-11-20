"""Nebius Token Factory client (OpenAI-compatible).

The single integration point with the LLM provider. Retry, timeout, structured
output validation, cost estimation and call logging all live here.

Design choices
--------------
* ``response_schema`` may be a **Pydantic model class** (preferred: the JSON
  schema is derived from it and the reply is fully validated into an instance)
  or a **JSON-schema dict** (sent as-is; the reply is checked to be a JSON
  object with the schema's ``required`` keys, since no JSON-schema validator is
  a dependency). ``None`` means ``{"type": "json_object"}`` and any JSON object
  is accepted.
* Constructing the client never touches the network. The OpenAI-like client is
  injectable (``client=``); by default an ``AsyncOpenAI`` is built lazily from
  Settings with ``max_retries=0`` so the only retry is ours.
* Logging: a ``Nebius_Call_Log`` row is written whenever the provider returned
  token usage (successful calls, and parse failures, which still cost money).
  Timeouts and API errors return no usage, so nothing is logged for them.
  Message contents, payloads and API keys are never logged.
* Reasoning: per call purpose, from ``Settings.NEBIUS_REASONING_BY_PURPOSE``. Off sends
  ``extra_body={"chat_template_kwargs": {"enable_thinking": False}}``; on sends nothing.
* Cost: ``tokens / 1000 * rate`` from ``Settings.NEBIUS_MODEL_RATES``. A model
  without a rate costs ``0`` (no crash).
"""

from __future__ import annotations

import datetime as dt
import json
import time
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

import openai
from pydantic import BaseModel, ValidationError

from agentbu.config import Settings
from agentbu.repository import NebiusLogInput

ChatMessage = dict[str, Any]
ResponseSchema = type[BaseModel] | dict[str, Any] | None

# The budget group of the request being served: ``"public"`` on a public route, ``"judges"`` with a judges' code, else ``None``.
# A dependency sets it for the request; the client reads it, logs the call with the group as the purpose prefix
# (``public_generation``) and holds the group to its own daily cap. An app cannot forget to tag a call: the tag is not its choice.
CALL_GROUP: ContextVar[str | None] = ContextVar("agentbu_nebius_call_group", default=None)
GROUP_CAPS: dict[str, str] = {
    "public": "NEBIUS_PUBLIC_DAILY_COST_CAP_USD",
    "judges": "NEBIUS_JUDGES_DAILY_COST_CAP_USD",
}


def grouped_purpose(group: str | None, purpose: str) -> str:
    """The purpose as logged: prefixed with the group (once) when the call belongs to one."""
    if not group or purpose.startswith(f"{group}_"):
        return purpose
    return f"{group}_{purpose}"

_ATTEMPTS = 2  # first try + one retry on timeout


class NebiusError(Exception):
    """Base class for Nebius failures. ``str(exc)`` is human-readable."""


class NebiusTimeoutError(NebiusError):
    def __init__(self, message: str = "The AI service timed out. Please try again.") -> None:
        super().__init__(message)


class NebiusParseError(NebiusError):
    def __init__(
        self, message: str = "The AI service returned an unusable answer. Please try again."
    ) -> None:
        super().__init__(message)


class NebiusAPIError(NebiusError):
    def __init__(
        self, message: str = "The AI service is unavailable right now. Please try again."
    ) -> None:
        super().__init__(message)


class NebiusDailyLimitError(NebiusError):
    """Today's estimated Nebius cost reached ``NEBIUS_DAILY_COST_CAP_USD``; nothing was sent to Nebius."""

    def __init__(self, message: str = "The daily limit of AI use has been reached. Please try again tomorrow.") -> None:
        super().__init__(message)


class NebiusLogSink(Protocol):
    """Anything with ``MemoryRepository.log_nebius_call``'s shape. A sink that also has ``nebius_cost_since`` enables the daily cap."""

    async def log_nebius_call(self, business_id: UUID, entry: NebiusLogInput) -> None: ...


@dataclass(frozen=True)
class NebiusResponse:
    """Result of a completion. ``parsed`` is a model instance or a dict."""

    parsed: Any
    raw_text: str
    model_id: str
    input_tokens: int
    output_tokens: int
    estimated_cost: Decimal
    latency_ms: int


class NebiusClient:
    def __init__(
        self,
        settings: Settings,
        *,
        client: Any | None = None,
        log_sink: NebiusLogSink | None = None,
    ) -> None:
        self._settings = settings
        self._log_sink = log_sink
        self._client = client or openai.AsyncOpenAI(
            api_key=settings.NEBIUS_API_KEY,
            base_url=settings.NEBIUS_BASE_URL,
            timeout=settings.NEBIUS_TIMEOUT_S,
            max_retries=0,
        )

    # -- public API --------------------------------------------------------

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
        """One completion. ``max_tokens`` caps the reply's length when set (sent to the provider); ``None`` sends nothing, so
        the request is exactly what it was before the parameter existed."""
        if max_tokens is not None and (isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1):
            raise ValueError("max_tokens must be a positive integer or None")
        group = CALL_GROUP.get()
        await self._ensure_under_daily_cap(group)
        logged_purpose = grouped_purpose(group, purpose)
        response_format = self._response_format(response_schema, purpose)
        start = time.perf_counter()
        completion = await self._call_with_retry(
            messages, response_format, model_id, self._extra_body(purpose), max_tokens
        )
        latency_ms = int((time.perf_counter() - start) * 1000)

        usage = getattr(completion, "usage", None)
        input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        cost = self.estimate_cost(model_id, input_tokens, output_tokens)

        try:
            raw = completion.choices[0].message.content or ""
            parsed = self._parse(raw, response_schema)
        except NebiusParseError:
            await self._log(
                business_id, model_id, input_tokens, output_tokens, cost, latency_ms, logged_purpose, usage
            )
            raise
        except (AttributeError, IndexError, TypeError) as exc:
            raise NebiusParseError() from exc

        await self._log(
            business_id, model_id, input_tokens, output_tokens, cost, latency_ms, logged_purpose, usage
        )
        return NebiusResponse(
            parsed=parsed,
            raw_text=raw,
            model_id=model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost=cost,
            latency_ms=latency_ms,
        )

    def estimate_cost(self, model_id: str, input_tokens: int, output_tokens: int) -> Decimal:
        """USD estimate from the rate table; unknown model -> ``Decimal(0)``."""
        rate = self._settings.NEBIUS_MODEL_RATES.get(model_id)
        if rate is None:
            return Decimal(0)
        return (
            Decimal(str(rate.input_per_1k)) * input_tokens
            + Decimal(str(rate.output_per_1k)) * output_tokens
        ) / 1000

    # -- internals ---------------------------------------------------------
    async def _ensure_under_daily_cap(self, group: str | None = None) -> None:
        """Refuse the call when today's logged cost (UTC day, all businesses) has reached the cap.

        Only a sink that can sum the log enforces it (the real repository); without one there is nothing to count.
        Concurrent calls can overshoot the cap by what is in flight, which is a few cents.

        A call made for a **group** (public access, a judges' code: see ``CALL_GROUP``) is also held to the group's own cap, summed
        over the calls logged with the group's purpose prefix, so strangers cannot use up the owner's own budget.
        """
        total_since = getattr(self._log_sink, "nebius_cost_since", None)
        if total_since is None:
            return
        midnight = dt.datetime.now(dt.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        if await total_since(midnight) >= self._settings.NEBIUS_DAILY_COST_CAP_USD:
            raise NebiusDailyLimitError()
        cap_name = GROUP_CAPS.get(group) if group else None
        if cap_name is not None:
            group_total = await total_since(midnight, purpose_prefix=f"{group}_")
            if group_total >= getattr(self._settings, cap_name):
                raise NebiusDailyLimitError()


    @staticmethod
    def _response_format(schema: ResponseSchema, purpose: str) -> dict[str, Any]:
        if schema is None:
            return {"type": "json_object"}
        if isinstance(schema, type) and issubclass(schema, BaseModel):
            name, body = schema.__name__, schema.model_json_schema()
        else:
            name, body = str(schema.get("title") or purpose or "response"), schema
        return {
            "type": "json_schema",
            "json_schema": {"name": name, "schema": body, "strict": True},
        }

    def _extra_body(self, purpose: str) -> dict[str, Any] | None:
        """Provider-specific body fields: switch reasoning off when the purpose's setting says so.

        Reasoning on sends nothing, so the model's default applies.
        """
        if self._settings.reasoning_enabled(purpose):
            return None
        return {"chat_template_kwargs": {"enable_thinking": False}}

    async def _call_with_retry(
        self,
        messages: list[ChatMessage],
        response_format: dict[str, Any],
        model_id: str,
        extra_body: dict[str, Any] | None,
        max_tokens: int | None = None,
    ) -> Any:
        for attempt in range(_ATTEMPTS):
            try:
                return await self._client.chat.completions.create(
                    model=model_id,
                    messages=messages,
                    response_format=response_format,
                    timeout=self._settings.NEBIUS_TIMEOUT_S,
                    **({"extra_body": extra_body} if extra_body else {}),
                    **({"max_tokens": max_tokens} if max_tokens is not None else {}),
                )
            except openai.APITimeoutError as exc:  # before APIConnectionError (its parent)
                if attempt == _ATTEMPTS - 1:
                    raise NebiusTimeoutError() from exc
            except openai.OpenAIError as exc:
                raise NebiusAPIError() from exc
        raise NebiusTimeoutError()  # pragma: no cover

    @staticmethod
    def _parse(raw: str, schema: ResponseSchema) -> Any:
        try:
            if isinstance(schema, type) and issubclass(schema, BaseModel):
                return schema.model_validate_json(raw)
            data = json.loads(raw)
        except (ValidationError, ValueError) as exc:
            raise NebiusParseError() from exc
        if not isinstance(data, dict):
            raise NebiusParseError()
        if isinstance(schema, dict):
            missing = [k for k in schema.get("required", []) if k not in data]
            if missing:
                raise NebiusParseError()
        return data

    async def _log(
        self,
        business_id: UUID,
        model_id: str,
        input_tokens: int,
        output_tokens: int,
        cost: Decimal,
        latency_ms: int,
        purpose: str,
        usage: Any,
    ) -> None:
        if self._log_sink is None or usage is None:
            return
        await self._log_sink.log_nebius_call(
            business_id,
            NebiusLogInput(model_id, input_tokens, output_tokens, cost, latency_ms, purpose),
        )


__all__ = [
    "CALL_GROUP",
    "GROUP_CAPS",
    "NebiusAPIError",
    "NebiusClient",
    "NebiusDailyLimitError",
    "NebiusError",
    "NebiusLogSink",
    "NebiusParseError",
    "NebiusResponse",
    "NebiusTimeoutError",
]
