"""Runtime limits and network settings of the API, injectable for tests.

``create_app`` stores one :class:`AppLimits` on ``app.state``; ``create_default_app`` builds it from
:class:`agentbu.config.Settings`, or from the limits an app offers (an app subclasses ``AppLimits`` to add its own
fields). Tests pass their own values (for example a small rate limit), so no test needs the real environment.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agentbu.config import Settings

RATE_KINDS = ("capture", "generation")


def split_csv(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


@dataclass(frozen=True)
class AppLimits:
    captures_per_hour: int = 30
    generations_per_hour: int = 30
    cors_allowed_origins: tuple[str, ...] = ()
    # Photos.
    photo_store: str = "db"
    photo_max_bytes: int = 10_485_760
    photo_max_pixels: int = 40_000_000
    photo_note_max_chars: int = 2000

    def limit_for(self, kind: str) -> int:
        if kind == "capture":
            return self.captures_per_hour
        if kind == "generation":
            return self.generations_per_hour
        raise ValueError(f"unknown rate kind: {kind!r}")

    @classmethod
    def from_settings(cls, settings: Settings) -> AppLimits:
        return cls(**cls._base_fields(settings))

    @staticmethod
    def _base_fields(settings: Settings) -> dict[str, object]:
        return {
            "captures_per_hour": settings.RATE_LIMIT_CAPTURES_PER_HOUR,
            "generations_per_hour": settings.RATE_LIMIT_GENERATIONS_PER_HOUR,
            "cors_allowed_origins": split_csv(settings.CORS_ALLOWED_ORIGINS),
            "photo_store": settings.PHOTO_STORE,
            "photo_max_bytes": settings.PHOTO_MAX_BYTES,
            "photo_max_pixels": settings.PHOTO_MAX_PIXELS,
            "photo_note_max_chars": settings.PHOTO_NOTE_MAX_CHARS,
        }


__all__ = ["AppLimits", "RATE_KINDS", "split_csv"]
