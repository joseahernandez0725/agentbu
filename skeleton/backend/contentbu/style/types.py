"""Style pack interface types.

A style pack is the only thing an industry app adds to the skeleton. These are
types only; concrete checks, packs and the loader live elsewhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment

from contentbu.schemas import RetainedClaim

_ENV = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)


class PromptTemplate:
    """Jinja2-backed prompt template (sandboxed, strict undefined)."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._template = _ENV.from_string(source)

    def render(self, **context: object) -> str:
        """Render with the given context; a missing variable raises UndefinedError."""
        return self._template.render(**context)


@dataclass(frozen=True)
class Network:
    slug: str
    max_length: int
    display_name: str


@dataclass(frozen=True)
class AdvisoryRule:
    slug: str
    description: str
    prompt_instruction: str


@dataclass(frozen=True)
class CheckResult:
    check_slug: str
    passed: bool
    reason: str | None = None
    # Structured, JSON-serializable facts about the failure (for example the uncovered
    # numbers). Clients build their own plain-language message from it.
    data: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class DeterministicCheck(Protocol):
    slug: str

    def check(self, post_text: str, claims: list[RetainedClaim], network: Network) -> CheckResult: ...


@runtime_checkable
class StylePack(Protocol):
    slug: str
    generation_prompt: PromptTemplate
    idea_prompt: PromptTemplate
    classification_prompt: PromptTemplate
    review_prompt: PromptTemplate

    def network(self, slug: str) -> Network: ...

    def networks(self) -> dict[str, Network]: ...

    @property
    def deterministic_checks(self) -> list[DeterministicCheck]: ...

    @property
    def advisory_rules(self) -> list[AdvisoryRule]: ...
