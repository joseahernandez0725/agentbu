"""Unit tests for style pack interface types (Requirements 7.1, 9.3, 10.1, 10.3)."""

import dataclasses

import pytest
from jinja2 import UndefinedError
from jinja2.exceptions import SecurityError

from contentbu.schemas import RetainedClaim
from contentbu.style import (
    AdvisoryRule,
    CheckResult,
    DeterministicCheck,
    Network,
    PromptTemplate,
    StylePack,
)


def test_prompt_template_renders():
    assert PromptTemplate("Hi {{ name }}").render(name="Jose") == "Hi Jose"


def test_prompt_template_strict_undefined():
    with pytest.raises(UndefinedError):
        PromptTemplate("Hi {{ name }}").render()


def test_prompt_template_is_sandboxed():
    with pytest.raises(SecurityError):
        PromptTemplate("{{ x.__class__.__mro__ }}").render(x=1)


def test_dataclasses_frozen_and_equal():
    n = Network("x", 280, "X")
    assert n == Network("x", 280, "X")
    with pytest.raises(dataclasses.FrozenInstanceError):
        n.max_length = 1  # type: ignore[misc]
    r = AdvisoryRule("a", "d", "p")
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.slug = "b"  # type: ignore[misc]
    c = CheckResult("len", True)
    assert c.reason is None
    with pytest.raises(dataclasses.FrozenInstanceError):
        c.passed = False  # type: ignore[misc]


class _FakeCheck:
    slug = "fake"

    def check(self, post_text: str, claims: list[RetainedClaim], network: Network) -> CheckResult:
        return CheckResult(self.slug, len(post_text) <= network.max_length)


class _FakePack:
    slug = "fake-industry"
    generation_prompt = PromptTemplate("g")
    idea_prompt = PromptTemplate("i")
    classification_prompt = PromptTemplate("c")
    review_prompt = PromptTemplate("r")

    def network(self, slug: str) -> Network:
        return self.networks()[slug]

    def networks(self) -> dict[str, Network]:
        return {"x": Network("x", 280, "X")}

    @property
    def deterministic_checks(self) -> list[DeterministicCheck]:
        return [_FakeCheck()]

    @property
    def advisory_rules(self) -> list[AdvisoryRule]:
        return []


def test_fakes_satisfy_protocols():
    pack = _FakePack()
    assert isinstance(_FakeCheck(), DeterministicCheck)
    assert isinstance(pack, StylePack)
    assert pack.deterministic_checks[0].check("hi", [], pack.network("x")).passed
