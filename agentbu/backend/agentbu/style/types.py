"""Types shared by the industries and by every app's style pack.

An industry (``agentbu/industries/<industry>/industry.py``) says what a business in that trade has: rule data
fields, required lines, languages, trade terms. An app adds its own half (prompts, networks, hard and
advisory rules, depending on the app). These are types only; concrete checks, industries and loaders live elsewhere.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlsplit

from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment

from agentbu.schemas import RetainedClaim

_ENV = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)


class PromptTemplate:
    """Jinja2-backed prompt template (sandboxed, strict undefined)."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._template = _ENV.from_string(source)

    def render(self, **context: object) -> str:
        """Render with the given context; a missing variable raises UndefinedError."""
        return self._template.render(**context)


_PARAM_RE = re.compile(r"[A-Za-z0-9_]+")
_DOMAIN_RE = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")


@dataclass(frozen=True)
class Network:
    """A network of a pack: its limit and, for publishing, where the owner posts.

    ``open_url`` is where the owner posts (https only; empty: no link). ``text_param`` is the query parameter that carries
    prefilled text, or empty when the network documents none. ``post_domains`` are the host names a public post link may be on.
    """

    slug: str
    max_length: int
    display_name: str
    open_url: str = ""
    text_param: str = ""
    post_domains: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.open_url:
            parts = urlsplit(self.open_url)
            if parts.scheme != "https" or not parts.hostname:
                raise ValueError(f"network {self.slug!r}: open_url must be an https URL")
        if self.text_param and not self.open_url:
            raise ValueError(f"network {self.slug!r}: text_param needs an open_url")
        if self.text_param and not _PARAM_RE.fullmatch(self.text_param):
            raise ValueError(f"network {self.slug!r}: text_param must be a plain parameter name")
        for domain in self.post_domains:
            if not _DOMAIN_RE.fullmatch(domain):
                raise ValueError(f"network {self.slug!r}: post_domains must be lower-case host names")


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
    # language -> words that make a sentence first person, from the pack (``own_voice`` check). Empty: not checked.
    first_person_words: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    # For ``no_private_facts``: the business's private text by profile field name, and its public strings (a private value
    # that is also public does not count). Both default to empty: an app that does not answer strangers is not affected.
    private_values: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    public_values: tuple[str, ...] = ()


@runtime_checkable
class DeterministicCheck(Protocol):
    slug: str

    def check(self, post_text: str, claims: list[RetainedClaim], network: Network) -> CheckResult: ...


@runtime_checkable
class Industry(Protocol):
    """What an industry declares. Only ``slug`` is required; every capability has a default.

    Optional capabilities, read through ``agentbu.style.capabilities``:

    * ``languages: tuple[str, ...]``: languages the industry supports, in order; default ``("en",)``
    * ``default_languages: tuple[str, ...]``: languages used when neither the request nor the profile names any
    * ``rule_data_fields: tuple[RuleDataField, ...]``: business data the rules need; default ``()``
    * ``required_lines(rule_data) -> tuple[str, ...]``: lines every text must contain; may raise
      :class:`RuleDataError`; default ``()``
    * ``trade_terms: frozenset[str]``: capitalized words the photo guard allows; default empty
    """

    slug: str


@runtime_checkable
class CheckPack(Protocol):
    """What the post checks need from an app's pack: the checks to run. The other capabilities (languages, required
    lines, first-person words) are read through ``agentbu.style.capabilities`` and have defaults."""

    @property
    def deterministic_checks(self) -> list[DeterministicCheck]: ...
