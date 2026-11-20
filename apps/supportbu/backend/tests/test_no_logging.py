"""Property P12 (required): nothing a customer typed reaches a log, an error answer or an exception text, in any path and mode.
And a syntax-tree test: only ``supportbu.events`` may log, with a constant message; no module prints."""
from __future__ import annotations

import ast
import logging
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from agentbu.components.fakes import FakeNebiusClient
from agentbu.components.nebius import NebiusAPIError
from agentbu.tools.handoff import HandoffStoreError
from app_support import GOOD, LIVE, business, conversation_url, customer, http, make_app, model_turn

PACKAGE = Path(__file__).resolve().parents[1] / "supportbu"
_marker = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=6, max_size=12).map(lambda s: f"zqlog{s}")


def _logged(caplog) -> str:
    return "\n".join(f"{r.name} {r.getMessage()} {r.exc_text or ''} {r.stack_info or ''}" for r in caplog.records)


async def _store_fails(*args, **kwargs):
    raise HandoffStoreError("the hand-off could not be stored")


PATHS = ["handoff", "price", "limited", "store_failure", "provider_failure", "demo", "bad_body"]


@pytest.mark.integration
@settings(max_examples=14, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(marker=_marker, path=st.sampled_from(PATHS))
async def test_p12_no_customer_text_in_any_log_or_error(session_factory, caplog, monkeypatch, marker, path):
    caplog.clear()
    caplog.set_level(logging.DEBUG)
    name, email = f"Ana {marker}", f"{marker}@example.com"
    turns = customer(f"Fix my {marker} faucet in Santa Clara next Monday", f"I'm {name}, {email}, call 408 555 0142")
    full = model_turn("Thanks", intent="quote", job=f"Fix my {marker} faucet", area="Santa Clara", when="Next Monday",
                      name=name, email=email)
    client = FakeNebiusClient.failing(NebiusAPIError()) if path == "provider_failure" else FakeNebiusClient(
        default=model_turn("It is $90", intent="price") if path == "price" else full)
    limits = {"handoffs_per_ip_per_hour": 1} if path == "limited" else {}
    with monkeypatch.context() as patch:
        if path == "store_failure":
            patch.setattr("supportbu.handoffs.HandoffRepository.create", _store_fails)
        async with business(session_factory) as bid:
            async with http(make_app(session_factory, [bid], client=client, **limits)) as c:
                responses = []
                if path == "limited":  # spend the one request first, then the next is over the limit
                    responses.append(await c.post(conversation_url(bid), json={"turns": turns}, headers=LIVE))
                body = {"turns": [{"role": "system", "text": marker}]} if path == "bad_body" else {"turns": turns, "choices": ["quote"]}
                responses.append(await c.post(conversation_url(bid), json=body, headers=GOOD if path == "demo" else LIVE))
    expected_last = {"limited": 429, "provider_failure": 502, "bad_body": 422}.get(path, 200)
    assert responses[-1].status_code == expected_last, (path, responses[-1].text[:200])
    assert marker not in _logged(caplog), path
    for r in responses:  # no answer echoes what was typed: replies are server sentences or the model's fixed reply here
        assert marker not in r.text, (path, r.status_code)


def _modules():
    return [p for p in PACKAGE.rglob("*.py") if "__pycache__" not in p.parts]


def test_only_the_events_module_logs_and_nothing_prints():
    for path in _modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "print":
                pytest.fail(f"{path.name} prints")
            if path.name != "events.py":
                if isinstance(node, ast.Import) and any(a.name == "logging" for a in node.names):
                    pytest.fail(f"{path.name} imports logging")
                if isinstance(node, ast.ImportFrom) and node.module == "logging":
                    pytest.fail(f"{path.name} imports from logging")


def test_the_events_module_logs_a_constant_message_with_checked_fields():
    tree = ast.parse((PACKAGE / "events.py").read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr in ("debug", "info", "warning", "error", "exception", "critical", "log")]
    assert len(calls) == 1
    assert isinstance(calls[0].args[0], ast.Constant) and "%s" in calls[0].args[0].value


def test_an_event_refuses_anything_but_ids_counts_and_rule_names():
    from uuid import uuid4

    from supportbu.events import log_event

    with pytest.raises(ValueError):
        log_event("a customer said hello", uuid4())
    with pytest.raises(ValueError):
        log_event("reply_refused", "not-a-uuid")  # type: ignore[arg-type]
    log_event("reply_refused", uuid4(), mode="live", rules=("price:currency_sign", "free text with spaces"))
