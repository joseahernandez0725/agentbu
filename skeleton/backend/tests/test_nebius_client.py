"""NebiusClient tests. No network: the OpenAI-like client is always a fake."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import httpx
import openai
import pytest
from pydantic import BaseModel
from sqlalchemy import delete

from contentbu.components.nebius import (
    NebiusAPIError,
    NebiusClient,
    NebiusError,
    NebiusParseError,
    NebiusTimeoutError,
)
from contentbu.config import ModelRate, Settings

MODEL = "fake/model"
REQ = httpx.Request("POST", "http://fake.invalid/v1/chat/completions")


class Verdict(BaseModel):
    classification: str


def make_settings(**kw) -> Settings:
    return Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://u:p@h/db",
        NEBIUS_API_KEY="test-key",
        NEBIUS_MODEL_RATES={MODEL: ModelRate(input_per_1k=0.5, output_per_1k=1.5)},
        **kw,
    )


def completion(content: str, prompt: int = 1000, completion_tokens: int = 2000):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion_tokens),
    )


class FakeOpenAI:
    """Replays scripted outcomes (values returned, exceptions raised)."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls.append(kwargs)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


class FakeSink:
    def __init__(self):
        self.rows: list[tuple] = []

    async def log_nebius_call(self, business_id, entry):
        self.rows.append((business_id, entry))


async def run(fake, sink=None, schema=Verdict, bid=None):
    client = NebiusClient(make_settings(), client=fake, log_sink=sink)
    return await client.complete(
        messages=[{"role": "user", "content": "secret owner text"}],
        response_schema=schema,
        model_id=MODEL,
        purpose="classification",
        business_id=bid or uuid4(),
    )


async def test_success_logs_row_and_parses():
    fake, sink, bid = FakeOpenAI(completion('{"classification": "personal"}')), FakeSink(), uuid4()
    res = await run(fake, sink, bid=bid)

    assert res.parsed == Verdict(classification="personal")
    assert (res.input_tokens, res.output_tokens) == (1000, 2000)
    assert res.estimated_cost == Decimal("3.5")  # 1*0.5 + 2*1.5
    assert len(fake.calls) == 1 and fake.calls[0]["model"] == MODEL
    [(logged_bid, entry)] = sink.rows
    assert logged_bid == bid
    assert (entry.model_id, entry.input_tokens, entry.output_tokens) == (MODEL, 1000, 2000)
    assert entry.estimated_cost == Decimal("3.5")
    assert entry.purpose == "classification"
    assert entry.latency_ms >= 0
    assert "secret" not in repr(entry)


def test_cost_unknown_model_is_zero():
    client = NebiusClient(make_settings(), client=FakeOpenAI())
    assert client.estimate_cost("no/rate", 5000, 5000) == Decimal(0)
    assert client.estimate_cost(MODEL, 2000, 0) == Decimal("1")


async def test_json_schema_vs_json_object_format():
    fake = FakeOpenAI(completion('{"classification": "x"}'), completion('{"a": 1}'), completion('{"a": 1}'))
    await run(fake, schema=Verdict)
    fmt = fake.calls[0]["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["name"] == "Verdict"
    assert "classification" in fmt["json_schema"]["schema"]["properties"]

    res = await run(fake, schema=None)
    assert fake.calls[1]["response_format"] == {"type": "json_object"}
    assert res.parsed == {"a": 1}

    d = {"title": "T", "type": "object", "required": ["a"]}
    await run(fake, schema=d)
    assert fake.calls[2]["response_format"]["json_schema"]["schema"] == d


async def test_single_timeout_then_success_makes_two_attempts():
    fake = FakeOpenAI(openai.APITimeoutError(request=REQ), completion('{"classification": "ok"}'))
    sink = FakeSink()
    res = await run(fake, sink)
    assert res.parsed.classification == "ok"
    assert len(fake.calls) == 2
    assert len(sink.rows) == 1


async def test_double_timeout_raises_and_saves_nothing():
    fake = FakeOpenAI(openai.APITimeoutError(request=REQ), openai.APITimeoutError(request=REQ))
    sink = FakeSink()
    with pytest.raises(NebiusTimeoutError) as ei:
        await run(fake, sink)
    assert len(fake.calls) == 2
    assert sink.rows == []
    assert isinstance(ei.value, NebiusError) and str(ei.value)


@pytest.mark.parametrize(
    "content",
    ["not json", "[1, 2]", '{"wrong": 1}', '{"classification": 5}', ""],
)
async def test_invalid_output_raises_parse_error(content):
    with pytest.raises(NebiusParseError):
        await run(FakeOpenAI(completion(content)))


async def test_dict_schema_missing_required_key_is_parse_error():
    with pytest.raises(NebiusParseError):
        await run(FakeOpenAI(completion("{}")), schema={"type": "object", "required": ["a"]})


async def test_malformed_response_object_is_parse_error():
    with pytest.raises(NebiusParseError):
        await run(FakeOpenAI(SimpleNamespace(choices=[], usage=None)))


async def test_parse_failure_with_usage_is_logged():
    sink = FakeSink()
    with pytest.raises(NebiusParseError):
        await run(FakeOpenAI(completion("nope")), sink)
    assert len(sink.rows) == 1


@pytest.mark.parametrize(
    "exc",
    [
        openai.APIConnectionError(request=REQ),
        openai.RateLimitError("slow down", response=httpx.Response(429, request=REQ), body=None),
        openai.AuthenticationError("bad key", response=httpx.Response(401, request=REQ), body=None),
        openai.InternalServerError("boom", response=httpx.Response(500, request=REQ), body=None),
    ],
)
async def test_api_errors_raise_nebius_api_error_without_retry(exc):
    fake, sink = FakeOpenAI(exc), FakeSink()
    with pytest.raises(NebiusAPIError):
        await run(fake, sink)
    assert len(fake.calls) == 1
    assert sink.rows == []


def test_construction_does_not_touch_network():
    # Default SDK client is built lazily-safe: no request is made on construction.
    client = NebiusClient(make_settings())
    assert isinstance(client._client, openai.AsyncOpenAI)
    assert str(client._client.base_url).startswith("https://api.tokenfactory.nebius.com")


@pytest.mark.integration
async def test_log_row_written_via_real_repository(session_factory):
    from contentbu.models import Business
    from contentbu.repository import MemoryRepository

    async with session_factory() as s:
        biz = Business(style_pack="professional-services")
        s.add(biz)
        await s.commit()
        bid = biz.id
    try:
        async with session_factory() as s:
            repo = MemoryRepository(s)
            await run(FakeOpenAI(completion('{"classification": "x"}')), repo, bid=bid)
            [row] = await repo.list_nebius_logs(bid)
            assert (row.model_id, row.input_tokens, row.output_tokens) == (MODEL, 1000, 2000)
            assert row.estimated_cost == Decimal("3.5")
            assert row.purpose == "classification"
    finally:
        async with session_factory() as s:
            await s.execute(delete(Business).where(Business.id == bid))
            await s.commit()
# -- reasoning per purpose (fakes only, no live Nebius) ---------------------------------
THINKING_OFF = {"chat_template_kwargs": {"enable_thinking": False}}
async def _call_purpose(purpose: str, **settings_kw):
    fake = FakeOpenAI(completion('{"classification": "ok"}'))
    client = NebiusClient(make_settings(**settings_kw), client=fake)
    await client.complete(
        messages=[{"role": "user", "content": "x"}],
        response_schema=Verdict,
        model_id=MODEL,
        purpose=purpose,
        business_id=uuid4(),
    )
    return fake.calls[0]
@pytest.mark.parametrize("purpose", ["classification", "idea", "llm_review"])
async def test_fast_purposes_turn_reasoning_off_by_default(purpose):
    call = await _call_purpose(purpose)
    assert call["extra_body"] == THINKING_OFF
async def test_generation_keeps_reasoning_on_by_default():
    call = await _call_purpose("generation")
    assert "extra_body" not in call
async def test_unknown_purpose_keeps_reasoning_on():
    call = await _call_purpose("something_else")
    assert "extra_body" not in call
async def test_reasoning_is_a_per_purpose_setting():
    call = await _call_purpose(
        "generation", NEBIUS_REASONING_BY_PURPOSE={"generation": False, "classification": True}
    )
    assert call["extra_body"] == THINKING_OFF
    call = await _call_purpose(
        "classification", NEBIUS_REASONING_BY_PURPOSE={"generation": False, "classification": True}
    )
    assert "extra_body" not in call
async def test_retry_after_timeout_keeps_the_reasoning_override():
    fake = FakeOpenAI(openai.APITimeoutError(request=REQ), completion('{"classification": "ok"}'))
    await run(fake)
    assert [c["extra_body"] for c in fake.calls] == [THINKING_OFF, THINKING_OFF]
