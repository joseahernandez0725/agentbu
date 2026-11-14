"""Style pack interface types.

A style pack is the only thing an industry app adds to the skeleton. These are
types only; concrete checks, packs and the loader live elsewhere.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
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


@dataclass(frozen=True)
class RuleDataField:
    """A business datum an industry's rules need (for example a license number).

    ``validate`` returns a plain message when the value is invalid, or ``None`` when it is valid.
    ``required_when`` decides, from the business's whole rule data, whether the field must be present:
    ``None`` means always required. A value that is present is validated whether or not it is required.
    """

    name: str
    description: str
    validate: Callable[[str], str | None]
    required_when: Callable[[Mapping[str, str]], bool] | None = None


class RuleDataError(ValueError):
    """Required lines could not be derived from the business's rule data.

    Carries the field name only, never the value (values may be private).
    """

    def __init__(self, field: str) -> None:
        super().__init__(f"invalid rule data: {field}")
        self.field = field


@dataclass(frozen=True)
class CheckContext:
    """What a check may read besides the Caption: the texts per language and the required lines."""

    texts: Mapping[str, str]  # language -> text, in pack order
    languages: tuple[str, ...]
    required_lines: tuple[str, ...]
    rule_data_error: str | None = None  # field name when required_lines could not be derived
    # The business's public contact facts, exactly as stored. ``number_coverage`` ignores an exact occurrence.
    business_facts: tuple[str, ...] = ()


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

    # Optional capabilities (all have defaults, read through ``contentbu.style.capabilities``):
    #   languages: tuple[str, ...]            languages the pack supports, in order; default ("en",). A post is written
    #                                         in a subset: the request's, else the profile's default, else all of them
    #   hard_rules_for(rule_data) -> tuple[str, ...]  hard rules that depend on the business's rule data; default ``hard_rules``
    #   capture_inputs: tuple[str, ...]       capture screens, first is home; "photo" enables photo upload; default ("text",)
    #   rule_data_fields: tuple[RuleDataField, ...]   business data the rules need; default ()
    #   required_lines(rule_data) -> tuple[str, ...]  lines every text must contain; may raise RuleDataError; default ()
    #   trade_terms: frozenset[str]           capitalized words the photo guard allows; default empty
