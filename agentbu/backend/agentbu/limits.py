"""Runtime limits and network settings of the API, injectable for tests.

``create_app`` stores one :class:`AppLimits` on ``app.state``; ``create_default_app`` builds it from
:class:`agentbu.config.Settings`, or from the limits an app offers (an app subclasses ``AppLimits`` to add its own
fields). Tests pass their own values (for example a small rate limit), so no test needs the real environment.

With several apps installed, ``agentbu.plugin.combine_limits`` builds one object that is an instance of every app's subclass, so
each app reads its own fields. The public-access fields live here because the public routes belong to the base's tools.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from uuid import UUID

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
    # Public access (agentbu.tools.public). A business is served only when listed; no key closes every public route.
    public_business_ids: tuple[UUID, ...] = ()
    public_per_ip_per_hour: int = 30
    public_per_business_per_hour: int = 300
    public_ip_hash_key: str = field(default="", repr=False)  # a secret: never in a repr or a log
    public_app_check: str = "required"
    # Hops of X-Forwarded-For that front ends add: the client is the hop this many places from the end (agentbu.tools.public.client_ip).
    public_trusted_proxy_hops: int = 1
    # Judges' codes: SHA-256 hashes only (agentbu.tools.public.resolve_mode).
    judges_code_hashes: tuple[str, ...] = field(default=(), repr=False)
    judges_guesses_per_hour: int = 10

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
            "public_business_ids": tuple(UUID(v) for v in split_csv(settings.PUBLIC_BUSINESS_IDS)),
            "public_per_ip_per_hour": settings.PUBLIC_PER_IP_PER_HOUR,
            "public_per_business_per_hour": settings.PUBLIC_PER_BUSINESS_PER_HOUR,
            "public_ip_hash_key": settings.PUBLIC_IP_HASH_KEY.get_secret_value(),
            "public_app_check": settings.PUBLIC_APP_CHECK,
            "public_trusted_proxy_hops": settings.PUBLIC_TRUSTED_PROXY_HOPS,
            "judges_code_hashes": tuple(h.lower() for h in split_csv(settings.JUDGES_CODE_HASHES.get_secret_value())),
            "judges_guesses_per_hour": settings.JUDGES_GUESSES_PER_HOUR,
        }


__all__ = ["AppLimits", "RATE_KINDS", "split_csv"]
