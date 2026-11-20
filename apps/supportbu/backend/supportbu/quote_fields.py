"""What the owner needs for a quote, checked by code (Requirement 6). Pure functions, no I/O.

The model proposes fields; this module decides which ones are kept. A field is kept only when its shape is valid and, for the area,
the name, the phone and the email, when the customer **typed** it (it appears in a customer turn, never only in a turn that claims to
be the assistant's). So the model cannot invent a contact, and a forged assistant turn cannot supply one.

The area rule is blunt on purpose: a street address always has a number, and an area ("Bay Area", "San José", "95112") has none or
only one standalone five-digit ZIP code. Anything else is refused and the customer is asked for the city or neighbourhood only.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields

from agentbu.tools.normalize import normalize

ORDER: tuple[str, ...] = ("job", "area", "when", "name", "contact")
NAMES: tuple[str, ...] = ("job", "area", "when", "name", "phone", "email")

_BOUNDS: dict[str, tuple[int, int]] = {
    "job": (3, 200),
    "area": (2, 80),
    "when": (3, 200),
    "name": (2, 80),
    "phone": (7, 30),
    "email": (6, 120),
}
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s.]{2,}$")
_PHONE_CHARS = re.compile(r"^\+?[\d\s().-]+$")
_DIGITS = re.compile(r"\d+")
_ZIP = re.compile(r"(?<!\d)\d{5}(?!\d)")
_SPACES = re.compile(r"\s+")


@dataclass(frozen=True)
class QuoteFields:
    job: str | None = None
    area: str | None = None
    when: str | None = None
    name: str | None = None
    phone: str | None = None
    email: str | None = None

    @property
    def contact(self) -> str | None:
        return self.phone or self.email

    def missing(self) -> tuple[str, ...]:
        """The steps still missing, in the order they are asked (``contact`` is a phone or an email)."""
        present = {"job": self.job, "area": self.area, "when": self.when, "name": self.name, "contact": self.contact}
        return tuple(step for step in ORDER if not present[step])

    @property
    def complete(self) -> bool:
        return not self.missing()

    @property
    def reachable(self) -> bool:
        """Enough for an incomplete request at the turn limit: a job, a name and a way to reach the customer."""
        return bool(self.job and self.name and self.contact)

    def as_dict(self) -> dict[str, str]:
        return {f.name: v for f in fields(self) if (v := getattr(self, f.name))}


@dataclass(frozen=True)
class Checked:
    fields: QuoteFields
    # Names of fields the model proposed and the code refused (for the next question; never logged with their values).
    rejected: tuple[str, ...] = ()


def clean(value: str) -> str:
    """Control and format characters removed, whitespace collapsed, trimmed."""
    kept = "".join(ch if unicodedata.category(ch)[0] != "C" else " " for ch in value)
    return _SPACES.sub(" ", kept).strip()


def _digits(text: str) -> str:
    return "".join(_DIGITS.findall(text))


def area_is_safe(value: str) -> bool:
    """No digit group other than one standalone five-digit ZIP code."""
    groups = _DIGITS.findall(value)
    return not groups or (len(groups) == 1 and bool(_ZIP.search(value)))


def _shape_ok(name: str, value: str) -> bool:
    low, high = _BOUNDS[name]
    if not low <= len(value) <= high:
        return False
    if name == "area":
        return area_is_safe(value)
    if name == "phone":
        return bool(_PHONE_CHARS.fullmatch(value)) and 10 <= len(_digits(value)) <= 15
    if name == "email":
        return bool(_EMAIL.fullmatch(value))
    return True


def _typed(name: str, value: str, customer_texts: Iterable[str]) -> bool:
    texts = list(customer_texts)
    if name == "phone":
        digits = _digits(value)
        return any(digits in _digits(t) for t in texts)
    needle = normalize(value)
    return bool(needle) and any(needle in normalize(t) for t in texts)


def check_fields(proposed: Mapping[str, object], customer_texts: Iterable[str]) -> Checked:
    """Keep the proposed fields that are valid and, where required, typed by the customer."""
    texts = [t for t in customer_texts if isinstance(t, str)]
    kept: dict[str, str] = {}
    rejected: list[str] = []
    for name in NAMES:
        raw = proposed.get(name)
        if not isinstance(raw, str) or not raw.strip():
            continue
        value = clean(raw)
        if not _shape_ok(name, value) or (name in ("area", "name", "phone", "email") and not _typed(name, value, texts)):
            rejected.append(name)
            continue
        kept[name] = value
    return Checked(QuoteFields(**kept), tuple(rejected))


def summary_of(found: QuoteFields) -> str:
    """One line for the owner, built by code from the kept fields (at most 200 characters)."""
    parts = [p for p in (found.job, found.area, found.when) if p]
    line = ", ".join(parts) or (found.name or "")
    return line[:200]


__all__ = ["Checked", "NAMES", "ORDER", "QuoteFields", "area_is_safe", "check_fields", "clean", "summary_of"]
