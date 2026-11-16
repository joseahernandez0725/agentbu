"""Application configuration (Settings).

Settings are read from environment variables. An optional ``.env`` file in
``skeleton/backend/`` is also read (resolved relative to this package, not the
current working directory). Real environment variables override ``.env``.
Secrets (API keys, database passwords) live only in the environment or in the
gitignored ``.env``; never commit them.

Environment variables
---------------------
=====================  ========  ==========================================================
Variable               Required  Default / meaning
=====================  ========  ==========================================================
DATABASE_URL           yes       SQLAlchemy async URL, e.g. ``postgresql+asyncpg://...``
TEST_DATABASE_URL      no        Separate database that tests may wipe. Tests skip without it.
NEBIUS_API_KEY         yes       Nebius Token Factory API key.
NEBIUS_BASE_URL        no        ``https://api.tokenfactory.nebius.com/v1/``
NEBIUS_TEXT_MODEL      no        ``nvidia/nemotron-3-super-120b-a12b`` (text generation)
NEBIUS_FAST_MODEL      no        ``nvidia/Nemotron-3_5-Lightning`` (classification, ideas)
NEBIUS_REVIEW_MODEL    no        Same as ``NEBIUS_FAST_MODEL`` (LLM advisory review)
NEBIUS_VISION_MODEL    no        ``nvidia/Nemotron-3.5-Super-VL`` (reads photos; verified by a real call)
NEBIUS_TIMEOUT_S       no        ``30`` (per-call timeout, seconds)
NEBIUS_REASONING_BY_PURPOSE  no  JSON map ``purpose -> bool``: reasoning on (``true``) or off
                                 (``false``) per call purpose. Default: classification, idea and
                                 llm_review and vision off (fast calls, same answer); generation on. A purpose
                                 not in the map keeps reasoning on. Off sends
                                 ``extra_body={"chat_template_kwargs": {"enable_thinking": False}}``.
RATE_LIMIT_CAPTURES_PER_HOUR      no  ``30``. Accepted captures per token per sliding hour (REST and MCP).
RATE_LIMIT_GENERATIONS_PER_HOUR   no  ``30``. Generations and post edits per token per sliding hour.
CAPTURE_MAX_CONTENT_CHARS         no  ``20000``. Longest capture content accepted (REST and MCP).
CAPTURE_MAX_SOURCES               no  ``10``. Most source links per capture (REST and MCP).
CORS_ALLOWED_ORIGINS              no  Comma-separated origins allowed cross-origin (the extension
                                      ``chrome-extension://<id>`` and PWA origins). Empty: none.
PUBLIC_DEMO_BUSINESS_IDS          no  Comma-separated business ids (UUIDs) listed by ``GET /api/demo-businesses`` so a visitor can pick them
                                      in the PWA's switcher. Empty (default): nothing is listed.
MCP_ALLOWED_HOSTS                 no  Comma-separated public host names of the MCP endpoint. Empty:
                                      localhost only. ``*`` disables the host check (quick tunnel only).
PHOTO_STORE                       no  ``db``. Where photo bytes live: the ``capture_photos`` table (Cloud Run has no
                                      persistent disk). Any other value fails at startup.
PHOTO_MAX_BYTES                   no  ``10485760``. Largest photo upload accepted, in bytes (413 above).
PHOTO_MAX_PIXELS                  no  ``40000000``. Largest decoded photo, in pixels (a decompression-bomb guard).
PHOTO_NOTE_MAX_CHARS              no  ``2000``. Longest note that goes with a photo.
NEBIUS_MODEL_RATES     no        JSON map ``model_id -> {input_per_1k, output_per_1k}`` in USD
                                 per 1K tokens, used for cost estimation. Default:
                                 super-120b: 0.0003 in / 0.0009 out ($0.30 / $0.90 per 1M);
                                 Lightning: 0.00006 in / 0.00024 out ($0.06 / $0.24 per 1M);
                                 Super-VL: 0.0003 in / 0.0009 out ($0.30 / $0.90 per 1M).
=====================  ========  ==========================================================

The style pack is per business (``businesses.style_pack``); there is no global
style-pack variable.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# contentbu/config.py -> contentbu/ -> skeleton/backend/
BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class ModelRate(BaseModel):
    """Cost of a model in USD per 1K tokens."""

    input_per_1k: float = Field(ge=0)
    output_per_1k: float = Field(ge=0)


DEFAULT_TEXT_MODEL = "nvidia/nemotron-3-super-120b-a12b"
DEFAULT_FAST_MODEL = "nvidia/Nemotron-3_5-Lightning"
# Verified with a real call and a real photo (scripts/vision_check.py): the Nebius id spells it "3.5", with a dot.
DEFAULT_VISION_MODEL = "nvidia/Nemotron-3.5-Super-VL"

DEFAULT_MODEL_RATES: dict[str, ModelRate] = {
    DEFAULT_TEXT_MODEL: ModelRate(input_per_1k=0.0003, output_per_1k=0.0009),
    DEFAULT_FAST_MODEL: ModelRate(input_per_1k=0.00006, output_per_1k=0.00024),
    # Nebius published rate: $0.30 in / $0.90 out per 1M tokens.
    DEFAULT_VISION_MODEL: ModelRate(input_per_1k=0.0003, output_per_1k=0.0009),
}


# Reasoning ("thinking") per call purpose. Fast calls skip it: on Nebius a classification
# took 0.4 s instead of 2.3 s with the same answer. Generation keeps it on.
DEFAULT_REASONING_BY_PURPOSE: dict[str, bool] = {
    "classification": False,
    "idea": False,
    "llm_review": False,
    "vision": False,
    "generation": True,
}


class DatabaseTestSettings(BaseSettings):
    """Minimal settings that only need the test database URL.

    Lets ``conftest.py`` find ``TEST_DATABASE_URL`` (env or ``.env``) without
    requiring the full set of required variables.
    """

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    TEST_DATABASE_URL: str | None = None


class Settings(DatabaseTestSettings):
    """ContentBu settings. See the module docstring for all variables and defaults."""

    # A rejected value is never printed: settings can hold secrets, and a startup error goes to the logs.
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    DATABASE_URL: str
    NEBIUS_API_KEY: str
    NEBIUS_BASE_URL: str = "https://api.tokenfactory.nebius.com/v1/"
    NEBIUS_TEXT_MODEL: str = DEFAULT_TEXT_MODEL
    NEBIUS_FAST_MODEL: str = DEFAULT_FAST_MODEL
    NEBIUS_REVIEW_MODEL: str | None = None  # falls back to NEBIUS_FAST_MODEL
    NEBIUS_VISION_MODEL: str = DEFAULT_VISION_MODEL
    NEBIUS_TIMEOUT_S: float = Field(default=30, gt=0)
    NEBIUS_MODEL_RATES: dict[str, ModelRate] = Field(
        default_factory=lambda: dict(DEFAULT_MODEL_RATES)
    )

    NEBIUS_REASONING_BY_PURPOSE: dict[str, bool] = Field(
        default_factory=lambda: dict(DEFAULT_REASONING_BY_PURPOSE)
    )

    # Capture limits and network settings (capture spec). See ``contentbu.limits.AppLimits``.
    RATE_LIMIT_CAPTURES_PER_HOUR: int = Field(default=30, ge=1)
    RATE_LIMIT_GENERATIONS_PER_HOUR: int = Field(default=30, ge=1)
    CAPTURE_MAX_CONTENT_CHARS: int = Field(default=20_000, ge=1)
    CAPTURE_MAX_SOURCES: int = Field(default=10, ge=1)
    CORS_ALLOWED_ORIGINS: str = ""
    MCP_ALLOWED_HOSTS: str = ""
    # Publishing: the businesses a visitor may pick without a token (read only).
    PUBLIC_DEMO_BUSINESS_IDS: str = ""
    # Photos.
    PHOTO_STORE: Literal["db"] = "db"
    PHOTO_MAX_BYTES: int = Field(default=10_485_760, ge=1)
    PHOTO_MAX_PIXELS: int = Field(default=40_000_000, ge=1)
    PHOTO_NOTE_MAX_CHARS: int = Field(default=2000, ge=1)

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

    @model_validator(mode="after")
    def _review_defaults_to_fast(self) -> Settings:
        if not self.NEBIUS_REVIEW_MODEL:
            self.NEBIUS_REVIEW_MODEL = self.NEBIUS_FAST_MODEL
        return self

    def reasoning_enabled(self, purpose: str) -> bool:
        """Whether reasoning is on for ``purpose``; a purpose not in the map keeps it on."""
        return self.NEBIUS_REASONING_BY_PURPOSE.get(purpose, True)


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide Settings instance."""
    return Settings()  # type: ignore[call-arg]
