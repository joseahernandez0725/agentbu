"""NebiusLLMReviewer tests (task 5.6). Fakes only: no network."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest

from contentbu.components import (
    GENERIC_REASON,
    AdvisoryFlag,
    FakeNebiusClient,
    LLMReviewer,
    NebiusLLMReviewer,
    ReviewResponse,
)
from contentbu.components.nebius import NebiusAPIError, NebiusParseError, NebiusTimeoutError
from contentbu.config import Settings
from contentbu.style.types import AdvisoryRule

_PACK_FILE = (
    Path(__file__).resolve().parents[3] / "apps" / "professional-services" / "style" / "pack.py"
)
POST = "Quarterly estimated taxes are due four times a year."
RULE_A = AdvisoryRule("rule_a", "Do not give advice.", "Flag direct advice.")
RULE_B = AdvisoryRule("rule_b", "Stay neutral.", "Flag opinions.")


class PackWithRules:
    """Real pack with its advisory rules replaced (everything else delegated)."""

    def __init__(self, base, rules):
        self._base = base
        self._rules = rules

    @property
    def advisory_rules(self):
        return list(self._rules)

    def __getattr__(self, name):
        return getattr(self._base, name)


@pytest.fixture(scope="module")
def pack():
    spec = importlib.util.spec_from_file_location("_ps_pack_for_reviewer", _PACK_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_pack()


@pytest.fixture
def two_rules(pack):
    return PackWithRules(pack, [RULE_A, RULE_B])


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://u:p@h/db",
        NEBIUS_API_KEY="test-key",
        NEBIUS_FAST_MODEL="acme/fast-test",
        NEBIUS_REVIEW_MODEL="acme/review-test",
    )


def make(fake, settings, business_id=None):
    return NebiusLLMReviewer(fake, settings, business_id=business_id or uuid4())


def flag(rule, flagged=True, reason="because"):
    return {"rule": rule, "flagged": flagged, "reason": reason}


async def test_call_parameters(settings, two_rules):
    bid = uuid4()
    fake = FakeNebiusClient([{"flags": []}])
    await make(fake, settings, bid).review(POST, two_rules)
    (call,) = fake.calls
    assert call.model_id == "acme/review-test"
    assert call.purpose == "llm_review"
    assert call.business_id == bid
    assert call.response_schema is ReviewResponse


async def test_review_model_falls_back_to_fast(pack):
    s = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://u:p@h/db",
        NEBIUS_API_KEY="k",
        NEBIUS_FAST_MODEL="acme/fast-test",
    )
    fake = FakeNebiusClient([{"flags": []}])
    await make(fake, s).review(POST, pack)
    assert fake.calls[0].model_id == "acme/fast-test"


async def test_only_flagged_entries_returned(settings, two_rules):
    fake = FakeNebiusClient(
        [{"flags": [flag("rule_a", False, "fine"), flag("rule_b", True, "opinionated")]}]
    )
    result = await make(fake, settings).review(POST, two_rules)
    assert result == [AdvisoryFlag(rule="rule_b", reason="opinionated")]


async def test_unknown_rule_ignored(settings, two_rules):
    fake = FakeNebiusClient([{"flags": [flag("invented"), flag("rule_a", reason="r")]}])
    result = await make(fake, settings).review(POST, two_rules)
    assert result == [AdvisoryFlag(rule="rule_a", reason="r")]


@pytest.mark.parametrize("reason", ["", "   "])
async def test_empty_reason_gets_generic(reason, settings, two_rules):
    fake = FakeNebiusClient([{"flags": [flag("rule_a", reason=reason)]}])
    result = await make(fake, settings).review(POST, two_rules)
    assert result == [AdvisoryFlag(rule="rule_a", reason=GENERIC_REASON)]


async def test_missing_reason_gets_generic(settings, two_rules):
    fake = FakeNebiusClient([{"flags": [{"rule": "rule_a", "flagged": True}]}])
    result = await make(fake, settings).review(POST, two_rules)
    assert [f.reason for f in result] == [GENERIC_REASON]


async def test_dedupe_by_rule_keeps_order_and_first(settings, two_rules):
    fake = FakeNebiusClient(
        [
            {
                "flags": [
                    flag("rule_b", reason="first b"),
                    flag("rule_a", reason="a"),
                    flag("rule_b", reason="second b"),
                ]
            }
        ]
    )
    result = await make(fake, settings).review(POST, two_rules)
    assert result == [
        AdvisoryFlag(rule="rule_b", reason="first b"),
        AdvisoryFlag(rule="rule_a", reason="a"),
    ]


async def test_unflagged_duplicate_does_not_shadow_later_flag(settings, two_rules):
    fake = FakeNebiusClient([{"flags": [flag("rule_a", False), flag("rule_a", True, "late")]}])
    result = await make(fake, settings).review(POST, two_rules)
    assert result == [AdvisoryFlag(rule="rule_a", reason="late")]


async def test_no_rules_returns_empty_without_calling(settings, pack):
    fake = FakeNebiusClient()
    result = await make(fake, settings).review(POST, PackWithRules(pack, []))
    assert result == []
    assert fake.calls == []


async def test_prompt_contains_post_and_rules(settings, two_rules):
    fake = FakeNebiusClient([{"flags": []}])
    await make(fake, settings).review(POST, two_rules)
    (call,) = fake.calls
    assert len(call.messages) == 1
    prompt = call.messages[0]["content"]
    assert POST in prompt
    for r in (RULE_A, RULE_B):
        assert r.slug in prompt
        assert r.prompt_instruction in prompt
    assert prompt == two_rules.review_prompt.render(
        post_text=POST, advisory_rules=[RULE_A, RULE_B], owner_language="en"
    )


@pytest.mark.parametrize(
    "error", [NebiusParseError(), NebiusTimeoutError(), NebiusAPIError()]
)
async def test_errors_propagate_unchanged(error, settings, two_rules):
    fake = FakeNebiusClient([error])
    with pytest.raises(type(error)) as info:
        await make(fake, settings).review(POST, two_rules)
    assert info.value is error


async def test_malformed_output_is_parse_error(settings, two_rules):
    fake = FakeNebiusClient([{"flags": [{"flagged": True}]}])
    with pytest.raises(NebiusParseError):
        await make(fake, settings).review(POST, two_rules)


def test_satisfies_protocol(settings):
    assert isinstance(make(FakeNebiusClient(), settings), LLMReviewer)
