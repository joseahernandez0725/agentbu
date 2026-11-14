"""Readers for the optional capabilities of a style pack, with defaults.

A pack that predates a capability (professional-services declares none) is unaffected: every reader
falls back to a default through ``getattr``. The skeleton never imports a pack module directly.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from contentbu.style.types import RuleDataField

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
