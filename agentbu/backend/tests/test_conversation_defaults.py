"""Two small additions to the model client: the ``conversation`` reasoning default and an optional ``max_tokens``."""
from __future__ import annotations

from uuid import uuid4

import pytest

from agentbu.components.fakes import FakeNebiusClient
from agentbu.components.nebius import NebiusClient
from agentbu.config import DEFAULT_REASONING_BY_PURPOSE
from agentbu.testing.nebius_support import MODEL, FakeOpenAI, Verdict, completion, make_settings


def test_a_conversation_runs_without_reasoning_and_an_unknown_purpose_still_reasons():
    settings = make_settings()
    assert DEFAULT_REASONING_BY_PURPOSE["conversation"] is False
    assert settings.reasoning_enabled("conversation") is False
    assert settings.reasoning_enabled("some_purpose_nobody_named") is True


async def _call(fake, **kw):
    client = NebiusClient(make_settings(), client=fake)
    return await client.complete(
        messages=[{"role": "user", "content": "x"}], response_schema=Verdict, model_id=MODEL, purpose="conversation",
        business_id=uuid4(), **kw,
    )


async def test_max_tokens_is_sent_when_set():
    fake = FakeOpenAI(completion('{"classification": "a"}'))
    await _call(fake, max_tokens=700)
    assert fake.calls[0]["max_tokens"] == 700


async def test_without_max_tokens_the_request_is_unchanged():
    fake = FakeOpenAI(completion('{"classification": "a"}'))
    await _call(fake)
    assert "max_tokens" not in fake.calls[0]


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "700"])
async def test_a_bad_max_tokens_is_refused_before_any_call(bad):
    fake = FakeOpenAI()
    with pytest.raises(ValueError):
        await _call(fake, max_tokens=bad)
    assert fake.calls == []


async def test_the_fake_client_records_max_tokens_and_old_callable_steps_still_work():
    seen = []

    def step(*, messages, response_schema, model_id, purpose, business_id):  # an old step: no max_tokens parameter
        seen.append(purpose)
        return {"classification": "ok"}

    fake = FakeNebiusClient([step, {"classification": "two"}])
    common = dict(messages=[], response_schema=Verdict, model_id=MODEL, purpose="p", business_id=uuid4())
    await fake.complete(**common)
    await fake.complete(**common, max_tokens=50)
    assert seen == ["p"]
    assert [c.max_tokens for c in fake.calls] == [None, 50]
