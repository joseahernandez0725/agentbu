"""Readers for the optional capabilities of a style pack, with defaults.

A pack that predates a capability (professional-services declares none) is unaffected: every reader
falls back to a default through ``getattr``. The base never imports an industry or pack module directly.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from agentbu.style.types import RuleDataField

DEFAULT_LANGUAGES: tuple[str, ...] = ("en",)
DEFAULT_CAPTURE_INPUTS: tuple[str, ...] = ("text",)


def pack_languages(pack: Any) -> tuple[str, ...]:
    """Ordered languages of a post's texts; the first is the primary one. Default ``("en",)``."""
    languages = tuple(getattr(pack, "languages", DEFAULT_LANGUAGES))
    return languages or DEFAULT_LANGUAGES


def pack_capture_inputs(pack: Any) -> tuple[str, ...]:
    """Capture screens the app offers, first is home. Default ``("text",)``."""
    inputs = tuple(getattr(pack, "capture_inputs", DEFAULT_CAPTURE_INPUTS))
    return inputs or DEFAULT_CAPTURE_INPUTS


def pack_rule_data_fields(pack: Any) -> tuple[RuleDataField, ...]:
    """Business data the industry's rules need. Default none."""
    return tuple(getattr(pack, "rule_data_fields", ()))


def pack_required_lines(pack: Any, rule_data: Mapping[str, str]) -> tuple[str, ...]:
    """Lines every post text must contain, derived from the business's rule data.

    Default none. A pack's ``required_lines`` may raise ``RuleDataError(field)``.
    """
    derive = getattr(pack, "required_lines", None)
    if derive is None:
        return ()
    return tuple(derive(rule_data))


def pack_trade_terms(pack: Any) -> frozenset[str]:
    """Capitalized words the photo guard allows. Default empty."""
    return frozenset(getattr(pack, "trade_terms", frozenset()))


def pack_hard_rules(pack: Any, rule_data: Mapping[str, str]) -> tuple[str, ...]:
    """Industry hard rules for this business. A pack whose rules depend on the business's rule data
    (a rule the owner turned off must not be mentioned) declares ``hard_rules_for``; otherwise ``hard_rules``."""
    for_business = getattr(pack, "hard_rules_for", None)
    if for_business is not None:
        return tuple(for_business(rule_data))
    return tuple(getattr(pack, "hard_rules", ()))


class InvalidLanguagesError(ValueError):
    """A request names languages the style pack does not support, none at all, or one twice (maps to 422)."""


def pack_default_languages(pack: Any) -> tuple[str, ...]:
    """The languages of a post when neither the request nor the business names any: the pack's optional
    ``default_languages`` (only those it supports, in its order), else every language it supports."""
    supported = pack_languages(pack)
    declared = tuple(getattr(pack, "default_languages", ()))
    return tuple(l for l in supported if l in declared) or supported


def check_languages(pack: Any, languages: Sequence[str]) -> bool:
    """True when ``languages`` is non-empty, has no repeat and every item is supported by the pack."""
    supported = pack_languages(pack)
    return bool(languages) and len(set(languages)) == len(languages) and all(l in supported for l in languages)


def resolve_post_languages(
    pack: Any,
    requested: Sequence[str] | None,
    default: Sequence[str] = (),
) -> tuple[str, ...]:
    """The languages (in order) a new post is written in.

    The request wins when it names any; otherwise the business's default; otherwise the pack's own default
    (``default_languages``, when it declares one); otherwise every language the pack supports. An invalid request raises :class:`InvalidLanguagesError`. A stored default that the pack no longer
    supports is filtered rather than raised, because the owner did not just ask for it.
    """
    if requested is not None:
        if not check_languages(pack, requested):
            raise InvalidLanguagesError("choose at least one language this app supports, each only once")
        return tuple(requested)
    supported = pack_languages(pack)
    usable = tuple(dict.fromkeys(l for l in default if l in supported))
    return usable or pack_default_languages(pack)


def pack_first_person_words(pack: Any) -> dict[str, tuple[str, ...]]:
    """Per language, the words that make a sentence speak as the owner. Default none (the ``own_voice`` check passes)."""
    declared = getattr(pack, "first_person_words", None) or {}
    return {lang: tuple(words) for lang, words in dict(declared).items()}
