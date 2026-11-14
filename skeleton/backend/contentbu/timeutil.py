"""Time helpers for the prompts: today's date in the business time zone."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "America/Los_Angeles"


def validate_timezone(name: str) -> str:
    """Return ``name`` when it is an IANA zone known to this system, else raise ValueError."""
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError(f"unknown time zone: {name!r}") from None
    return name


def today_in(timezone: str, now: dt.datetime | None = None) -> str:
    """For example ``"Sunday, November 8, 2026"``, in ``timezone`` (falls back to the default)."""
    moment = now or dt.datetime.now(dt.UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.UTC)
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        zone = ZoneInfo(DEFAULT_TIMEZONE)
    local = moment.astimezone(zone)
    return f"{local:%A}, {local:%B} {local.day}, {local.year}"


__all__ = ["DEFAULT_TIMEZONE", "today_in", "validate_timezone"]
