"""Property P9 (required): quote requests are limited per address and per business per hour, apart from the call limits."""
from __future__ import annotations

from uuid import UUID

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import func, select

from agentbu.components.fakes import FakeNebiusClient
from agentbu.models import OwnerHandoff
from agentbu.tools.public import keyed_hash
from app_support import LIVE, business, conversation_url, customer, http, info_url, make_app, model_turn
from supportbu.handoffs import KEY_PREFIX, handoff_keys

pytestmark = pytest.mark.integration

PER_IP, PER_BUSINESS = 2, 3
FULL = model_turn("Thanks", intent="quote", job="Fix a leaking faucet", area="Santa Clara", when="Next Monday",
                  name="Ana Ruiz", email="ana@example.com")
TURNS = customer("Faucet leaks in Santa Clara, next Monday", "Ana Ruiz, ana@example.com")


def _forwarded(address: int, forged: int | None) -> dict[str, str]:
    real = f"198.51.100.{address}"
    # The base reads the LAST hop (the one the platform adds); a first hop a client forges must not give it a new count.
    return {"X-Forwarded-For": f"10.0.0.{forged}, {real}" if forged is not None else real}


@settings(max_examples=15, deadline=None)
@given(attempts=st.lists(st.tuples(st.integers(0, 3), st.one_of(st.none(), st.integers(1, 250))), min_size=1, max_size=9))
async def test_p9_no_address_and_no_business_goes_over_its_limit(session_factory, attempts):
    async with business(session_factory) as bid:
        app = make_app(session_factory, [bid], client=FakeNebiusClient(default=FULL),
                       handoffs_per_ip_per_hour=PER_IP, handoffs_per_business_per_hour=PER_BUSINESS)
        per_address = {a: 0 for a in range(4)}
        total = 0
        async with http(app) as c:
            for address, forged in attempts:
                r = await c.post(conversation_url(bid), json={"turns": TURNS}, headers={**LIVE, **_forwarded(address, forged)})
                allowed = per_address[address] < PER_IP and total < PER_BUSINESS
                assert r.status_code == (200 if allowed else 429), (address, per_address, total, r.text)
                if allowed:
                    per_address[address] += 1
                    total += 1
                    assert r.json()["sent"] is True
                else:
                    assert int(r.headers["retry-after"]) > 0
            # The call limits are separate: the same address can still read the info route.
            assert (await c.get(info_url(bid), headers={**LIVE, **_forwarded(attempts[-1][0], None)})).status_code == 200
        async with session_factory() as session:
            stored = await session.scalar(select(func.count()).select_from(OwnerHandoff).where(OwnerHandoff.business_id == bid))
        assert stored == total


def test_the_hand_off_keys_are_their_own_namespace_and_hide_the_address():
    ip_key, business_key = handoff_keys("k" * 16, "198.51.100.7", UUID(int=5))
    assert "198.51.100.7" not in ip_key and len(ip_key) == 64 and ip_key != business_key
    assert ip_key != keyed_hash("k" * 16, "198.51.100.7")  # not the call limit's key for the same address
    assert KEY_PREFIX.endswith(":")
