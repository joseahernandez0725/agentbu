"""Minimal registry that maps a check slug to a DeterministicCheck factory.

Style packs declare their checks by slug (for example ``length_limit``) and
resolve them lazily through :func:`get_check`, so a pack never imports a check
class directly. Check implementations register themselves with
:func:`register_check`.
"""

from __future__ import annotations

from collections.abc import Callable

from contentbu.style.types import DeterministicCheck

CheckFactory = Callable[[], DeterministicCheck]

_REGISTRY: dict[str, CheckFactory] = {}


def register_check(slug: str, factory: CheckFactory) -> None:
    """Register ``factory`` (a zero-argument callable, e.g. a class) under ``slug``."""
    _REGISTRY[slug] = factory


def get_check(slug: str) -> DeterministicCheck:
    """Return a new check instance for ``slug``; unknown slugs raise a clear error."""
    try:
        factory = _REGISTRY[slug]
    except KeyError:
        known = ", ".join(sorted(_REGISTRY)) or "none"
        raise KeyError(f"No deterministic check registered for slug {slug!r} (registered: {known})") from None
    return factory()
