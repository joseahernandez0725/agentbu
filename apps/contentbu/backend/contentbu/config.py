"""ContentBu settings: the variables of the app, on top of the base ``Settings``.

=====================  ========  ==========================================================
Variable               Required  Default / meaning
=====================  ========  ==========================================================
CAPTURE_MAX_CONTENT_CHARS         no  ``20000``. Longest capture content accepted (REST and MCP).
CAPTURE_MAX_SOURCES               no  ``10``. Most source links per capture (REST and MCP).
PUBLIC_DEMO_BUSINESS_IDS          no  Comma-separated business ids (UUIDs) listed by ``GET /api/demo-businesses`` so a visitor can pick them
                                      in the PWA's switcher. Empty (default): nothing is listed.
MCP_ALLOWED_HOSTS                 no  Comma-separated public host names of the MCP endpoint. Empty:
                                      localhost only. ``*`` disables the host check (quick tunnel only).
CONTENTBU_INDUSTRIES_DIR          no  Folder with ``<industry>/pack.py`` and the prompts. Default: ``apps/contentbu/industries``.
=====================  ========  ==========================================================

The base variables (database, Nebius, rate limits, CORS, photos) are in ``agentbu.config``.
"""
from __future__ import annotations

from functools import lru_cache
from uuid import UUID

from pydantic import Field, ValidationError, field_validator

from agentbu.config import Settings, describe_env_file


class ContentBuSettings(Settings):
    """The base settings plus the capture, MCP and demo-business variables of ContentBu."""

    CAPTURE_MAX_CONTENT_CHARS: int = Field(default=20_000, ge=1)
    CAPTURE_MAX_SOURCES: int = Field(default=10, ge=1)
    MCP_ALLOWED_HOSTS: str = ""
    # Publishing: the businesses a visitor may pick without a token (read only).
    PUBLIC_DEMO_BUSINESS_IDS: str = ""

    @field_validator("PUBLIC_DEMO_BUSINESS_IDS")
    @classmethod
    def _demo_ids_are_uuids(cls, value: str) -> str:
        for part in value.split(","):
            if part.strip():
                try:
                    UUID(part.strip())
                except ValueError:
                    # Names the setting, never the value.
                    raise ValueError("PUBLIC_DEMO_BUSINESS_IDS holds an entry that is not a business id") from None
        return value


@lru_cache
def get_contentbu_settings() -> ContentBuSettings:
    """The process-wide ContentBu settings (same error message as the base ``get_settings``)."""
    try:
        return ContentBuSettings()  # type: ignore[call-arg]
    except ValidationError as exc:
        names = sorted({str(e["loc"][0]) for e in exc.errors() if e.get("loc")})
        raise RuntimeError(
            f"missing or invalid settings: {', '.join(names) or 'unknown'}; {describe_env_file()}"
        ) from None
