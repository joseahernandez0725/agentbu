"""Property P10 (required): an oversized conversation is refused before the model, and no accepted one is longer than the bounds."""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from agentbu.components.fakes import FakeNebiusClient
from app_support import LIVE, business, conversation_url, http, make_app, model_turn
from supportbu import schemas

_turn = st.fixed_dictionaries({
    "role": st.sampled_from(["customer", "assistant"]),
    "text": st.integers(0, 900).map(lambda n: "x" * n),
})
_body = st.fixed_dictionaries({"turns": st.lists(_turn, max_size=20)})


def _within(body: dict) -> bool:
    turns = body["turns"]
    return (
        len(turns) <= schemas.MAX_TURNS
        and sum(t["role"] == "customer" for t in turns) <= schemas.MAX_CUSTOMER_TURNS
        and all(len(t["text"]) <= (schemas.MAX_CUSTOMER_CHARS if t["role"] == "customer" else schemas.MAX_ASSISTANT_CHARS)
                for t in turns)
        and sum(len(t["text"]) for t in turns) <= schemas.MAX_TOTAL_CHARS
    )


@given(body=_body)
def test_p10_validation_accepts_exactly_the_bounded_conversations(body):
    try:
        schemas.ConversationIn.model_validate(body)
        accepted = True
    except ValidationError:
        accepted = False
    assert accepted == _within(body)


@pytest.mark.integration
@settings(max_examples=12, deadline=None)
@given(body=_body.filter(lambda b: not _within(b)))
async def test_p10_a_refused_body_never_reaches_the_model(session_factory, body):
    client = FakeNebiusClient(default=model_turn())
    async with business(session_factory) as bid:
        async with http(make_app(session_factory, [bid], client=client)) as c:
            r = await c.post(conversation_url(bid), json=body, headers=LIVE)
    assert r.status_code in (413, 422) and client.calls == []
