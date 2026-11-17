"""The daily cost cap of the Nebius client (deployment spec, owner decision 7). No network, no database."""
from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from agentbu.components.nebius import NebiusClient, NebiusDailyLimitError, NebiusError
from agentbu.testing.nebius_support import MODEL, FakeOpenAI, FakeSink, Verdict, completion, make_settings


class CountingSink(FakeSink):
    """A sink that knows today's total, like the repository."""

    def __init__(self, total: Decimal) -> None:
        super().__init__()
        self.total = total
        self.asked_since = []

    async def nebius_cost_since(self, since):
        self.asked_since.append(since)
        return self.total


async def _call(client: NebiusClient):
    return await client.complete(
        messages=[{"role": "user", "content": "owner text"}],
        response_schema=Verdict,
        model_id=MODEL,
        purpose="classification",
        business_id=uuid4(),
    )


amounts = st.decimals(min_value=Decimal(0), max_value=Decimal(50), places=4)


# Feature: deployment, Property D9: the daily cap refuses exactly the calls made at or over the cap, and never reaches Nebius
@settings(max_examples=200, deadline=None)
@given(total=amounts, cap=amounts)
async def test_d9_a_call_is_refused_exactly_when_today_has_reached_the_cap(total, cap):
    fake = FakeOpenAI(completion('{"classification": "ok"}'))
    sink = CountingSink(total)
    client = NebiusClient(make_settings(NEBIUS_DAILY_COST_CAP_USD=cap), client=fake, log_sink=sink)
    if total >= cap:
        with pytest.raises(NebiusDailyLimitError):
            await _call(client)
        assert fake.calls == [] and sink.rows == []  # nothing was sent and nothing was logged
    else:
        assert (await _call(client)).parsed.classification == "ok"
        assert len(fake.calls) == 1 and len(sink.rows) == 1


async def test_the_default_cap_is_one_dollar():
    assert make_settings().NEBIUS_DAILY_COST_CAP_USD == Decimal("1")
    client = NebiusClient(make_settings(), client=FakeOpenAI(), log_sink=CountingSink(Decimal("1")))
    with pytest.raises(NebiusDailyLimitError):
        await _call(client)


async def test_the_count_starts_at_midnight_utc():
    sink = CountingSink(Decimal(0))
    await _call(NebiusClient(make_settings(), client=FakeOpenAI(completion('{"classification": "ok"}')), log_sink=sink))
    [since] = sink.asked_since
    assert (since.hour, since.minute, since.second, since.microsecond) == (0, 0, 0, 0)
    assert since.utcoffset().total_seconds() == 0


async def test_a_sink_that_cannot_sum_the_log_enforces_nothing():
    fake = FakeOpenAI(completion('{"classification": "ok"}'))
    client = NebiusClient(make_settings(NEBIUS_DAILY_COST_CAP_USD=Decimal(0)), client=fake, log_sink=FakeSink())
    await _call(client)  # no nebius_cost_since: the fakes of other tests keep working
    assert len(fake.calls) == 1


def test_the_limit_error_is_a_nebius_error_with_a_plain_message():
    error = NebiusDailyLimitError()
    assert isinstance(error, NebiusError)
    assert "daily limit" in str(error).lower() and "tomorrow" in str(error).lower()


def test_a_negative_cap_is_refused_at_startup():
    with pytest.raises(ValueError):
        make_settings(NEBIUS_DAILY_COST_CAP_USD=Decimal("-1"))
