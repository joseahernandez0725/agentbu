"""Public versus private facts of a business.

What may be said to a stranger is an **allowlist**: the business's name, its public contact facts (``business_facts``) and
its ``public_info`` (services, hours, areas, written by the owner for the public). Everything else stored in the profile is
a Private_Value. A field added to the profile is private until it is named in ``PUBLIC_PROFILE_FIELDS``, and a test fails
until every profile column is classified, so a new field cannot become public by accident.

Pure functions over a profile-like object (the ORM row, the schema or any object with the same attributes).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from agentbu.tools.normalize import normalize

# The only profile fields a public answer may be written from.
PUBLIC_PROFILE_FIELDS: tuple[str, ...] = ("name", "business_facts", "public_info")
# Private text that a leak scan looks for: what the owner wrote about the business and its rules.
PRIVATE_CONTENT_FIELDS: tuple[str, ...] = (
    "description",
    "audience",
    "topics",
    "trusted_sources",
    "voice_samples",
    "hard_rules",
    "rule_data",
)
# Private settings: never public, not scanned for (they are not facts a customer could be told by mistake).
PRIVATE_SETTING_FIELDS: tuple[str, ...] = ("timezone", "owner_language", "default_languages")
# Bookkeeping columns of the profile row; neither public nor private text.
BOOKKEEPING_FIELDS: tuple[str, ...] = ("id", "business_id", "created_at", "updated_at")

MIN_PRIVATE_LENGTH = 4  # shorter values ("en", "CA") would match ordinary words

PUBLIC_INFO_KEYS: tuple[str, ...] = ("services", "hours", "areas")
_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "name": "Business",
        "phone": "Phone",
        "website": "Website",
        "email": "Email",
        "services": "Services",
        "hours": "Hours",
        "areas": "Areas served",
    },
    "es": {
        "name": "Negocio",
        "phone": "Tel\u00e9fono",
        "website": "Sitio web",
        "email": "Correo",
        "services": "Servicios",
        "hours": "Horario",
        "areas": "Zonas de servicio",
    },
}


@dataclass(frozen=True)
class PublicFacts:
    """What may be said to a stranger about one business."""

    name: str
    business_facts: Mapping[str, str]
    services: tuple[str, ...] = ()
    hours: tuple[str, ...] = ()
    areas: tuple[str, ...] = ()

    def values(self) -> tuple[str, ...]:
        """Every public string, for comparisons."""
        return (self.name, *self.business_facts.values(), *self.services, *self.hours, *self.areas)


def public_facts(profile: Any) -> PublicFacts:
    """The allowlist projection of ``profile``. Nothing but ``PUBLIC_PROFILE_FIELDS`` is read."""
    facts = getattr(profile, "business_facts", None) or {}
    info = getattr(profile, "public_info", None) or {}
    if not isinstance(info, Mapping):  # a schema object with the same names
        info = {key: getattr(info, key, ()) for key in PUBLIC_INFO_KEYS}
    if not isinstance(facts, Mapping):
        facts = {k: v for k in ("phone", "website", "email") if (v := getattr(facts, k, None))}
    return PublicFacts(
        name=str(getattr(profile, "name", "") or ""),
        business_facts={str(k): str(v) for k, v in facts.items() if v},
        services=tuple(str(v) for v in info.get("services") or ()),
        hours=tuple(str(v) for v in info.get("hours") or ()),
        areas=tuple(str(v) for v in info.get("areas") or ()),
    )


def public_context(profile: Any, language: str = "en") -> str:
    """The text a public answer may be written from: Public_Facts only, one labelled line each."""
    labels = _LABELS.get(language, _LABELS["en"])
    facts = public_facts(profile)
    lines = [f"{labels['name']}: {facts.name}"] if facts.name else []
    for key in ("phone", "website", "email"):
        if key in facts.business_facts:
            lines.append(f"{labels[key]}: {facts.business_facts[key]}")
    for key, values in (("services", facts.services), ("hours", facts.hours), ("areas", facts.areas)):
        if values:
            lines.append(f"{labels[key]}: " + "; ".join(values))
    return "\n".join(lines)


def _flatten(value: Any) -> Iterable[str]:
    if value is None:
        return
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _flatten(item)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _flatten(item)
    else:
        yield str(value)


def private_values(profile: Any) -> dict[str, tuple[str, ...]]:
    """Private text of the profile by field name, long enough to be looked for in an answer."""
    found: dict[str, tuple[str, ...]] = {}
    for name in PRIVATE_CONTENT_FIELDS:
        values = tuple(v for v in _flatten(getattr(profile, name, None)) if len(normalize(v)) >= MIN_PRIVATE_LENGTH)
        if values:
            found[name] = values
    return found


def find_leaks(
    text: str, private: Mapping[str, Iterable[str]], public_values: Iterable[str] = ()
) -> list[str]:
    """Names of the private fields whose text appears in ``text``.

    A private value that is itself a Public_Fact, or a piece of one (the same phone in both places, a private word that is also
    part of the business's name), is public and never counts. A private text that merely *contains* a public string does count:
    quoting the whole private sentence is a leak even when it also names the business. Returns field names only, never values.
    """
    haystack = f" {normalize(text)} "
    publics = [p for p in (normalize(v) for v in public_values) if p]
    leaked: list[str] = []
    for field_name, values in private.items():
        for value in values:
            needle = normalize(value)
            if len(needle) < MIN_PRIVATE_LENGTH or needle not in haystack:
                continue
            if any(needle in public for public in publics):
                continue
            leaked.append(field_name)
            break
    return leaked


def leaked_private_values(text: str, profile: Any) -> list[str]:
    """Names of the private profile fields whose text appears in ``text`` (see :func:`find_leaks`)."""
    return find_leaks(text, private_values(profile), public_facts(profile).values())


__all__ = [
    "BOOKKEEPING_FIELDS",
    "PRIVATE_CONTENT_FIELDS",
    "PRIVATE_SETTING_FIELDS",
    "PUBLIC_INFO_KEYS",
    "PUBLIC_PROFILE_FIELDS",
    "PublicFacts",
    "find_leaks",
    "leaked_private_values",
    "private_values",
    "public_context",
    "public_facts",
]
