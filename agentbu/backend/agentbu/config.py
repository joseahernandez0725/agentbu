"""Application configuration of the base (Settings).

Settings are read from environment variables. An optional ``.env`` file is also read: ``AGENTBU_ENV_FILE`` when
that variable is set, otherwise ``.env`` in the working directory (every documented command runs from a backend
folder). If no file is found, :func:`describe_env_file` says where it looked. Real environment variables override
``.env``. An app adds its own variables in its own settings class.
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
NEBIUS_DAILY_COST_CAP_USD  no    ``1``. Daily cap on the estimated Nebius cost (UTC day, all businesses). At the cap every
                                 Nebius call answers "daily limit reached" (503) instead of calling Nebius.
NEBIUS_REASONING_BY_PURPOSE  no  JSON map ``purpose -> bool``: reasoning on (``true``) or off
                                 (``false``) per call purpose. Default: classification, idea and
                                 llm_review and vision off (fast calls, same answer); generation on. A purpose
                                 not in the map keeps reasoning on. Off sends
                                 ``extra_body={"chat_template_kwargs": {"enable_thinking": False}}``.
RATE_LIMIT_CAPTURES_PER_HOUR      no  ``30``. Accepted captures per token per sliding hour.
RATE_LIMIT_GENERATIONS_PER_HOUR   no  ``30``. Generations and post edits per token per sliding hour.
CORS_ALLOWED_ORIGINS              no  Comma-separated origins allowed cross-origin (the extension
                                      ``chrome-extension://<id>`` and PWA origins). Empty: none.
PHOTO_STORE                       no  ``db``. Where photo bytes live: the ``capture_photos`` table (Cloud Run has no
                                      persistent disk). Any other value fails at startup.
PHOTO_MAX_BYTES                   no  ``10485760``. Largest photo upload accepted, in bytes (413 above).
PHOTO_MAX_PIXELS                  no  ``40000000``. Largest decoded photo, in pixels (a decompression-bomb guard).
PHOTO_NOTE_MAX_CHARS              no  ``2000``. Longest note that goes with a photo.
PUBLIC_BUSINESS_IDS               no  Comma-separated business ids that public routes may serve. Empty: none (404).
PUBLIC_IP_HASH_KEY                no  Secret key of the hash that stands for an address in the public limits. Empty: public
                                      routes are closed (503).
PUBLIC_APP_CHECK                  no  ``required`` (default: no App Check gate configured means closed) or ``off``
                                      (refused at startup unless the database is local).
FIREBASE_PROJECT_NUMBER           no  The Firebase project number whose App Check tokens public routes accept (``iss`` and
                                      ``aud`` are checked against it). Empty: no App Check gate, so public routes are closed.
PUBLIC_TRUSTED_PROXY_HOPS         no  ``1``. The client address is the hop of ``X-Forwarded-For`` this many places from the end
                                      (1: the last hop; behind Firebase Hosting, whose own server is the last hop, 2); with fewer
                                      hops the first one, with none the socket address. A value above 1 lets a request sent
                                      straight to the run.app address forge the earlier hops (App Check is still required).
PUBLIC_PER_IP_PER_HOUR            no  ``30``. Calls to public routes per address per sliding hour.
PUBLIC_PER_BUSINESS_PER_HOUR      no  ``300``. Calls to public routes per business per sliding hour.
NEBIUS_PUBLIC_DAILY_COST_CAP_USD  no  ``0.25``. Daily cap on calls whose purpose starts with ``public_`` (UTC day).
JUDGES_CODE_HASHES                no  Comma-separated SHA-256 hashes (hex) of the judges' codes. Never the code itself.
NEBIUS_JUDGES_DAILY_COST_CAP_USD  no  ``0.5``. Daily cap on live work done with a judges' code (UTC day).
JUDGES_GUESSES_PER_HOUR           no  ``10``. Wrong judges' codes per address per sliding hour, then 429.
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

import os
from functools import lru_cache
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE_VAR = "AGENTBU_ENV_FILE"


def env_file_path() -> Path:
    """The ``.env`` file to read: ``AGENTBU_ENV_FILE``, else ``.env`` in the working directory."""
    explicit = os.environ.get(ENV_FILE_VAR)
    return Path(explicit) if explicit else Path.cwd() / ".env"


ENV_FILE = env_file_path()


def describe_env_file() -> str:
    """One sentence saying which ``.env`` was looked for and whether it exists (never its contents)."""
    path = env_file_path()
    if path.is_file():
        return f"settings file: {path}"
    return (
        f"no settings file at {path} (looked there because {ENV_FILE_VAR} is "
        f"{'set' if os.environ.get(ENV_FILE_VAR) else 'not set, so the working directory is used'}); "
        "set the variables in the environment, run from the backend folder that holds .env, or set "
        f"{ENV_FILE_VAR}"
    )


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
    "public_price_review": False,
    # A live conversation with a stranger: a short structured reply, where waiting costs more than thinking gains.
    "conversation": False,
    # A short structured reply to a public review, read by the owner before anything is posted.
    "review_reply": False,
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
    """Settings of the base. See the module docstring for all variables and defaults."""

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
    # Daily cost cap in USD (UTC day), summed over every business from the call log. Once today's estimated cost reaches
    # it, every Nebius call is refused with "daily limit reached". 0 refuses every call; there is no "off" value on purpose.
    NEBIUS_DAILY_COST_CAP_USD: Decimal = Field(default=Decimal("1"), ge=0)
    NEBIUS_MODEL_RATES: dict[str, ModelRate] = Field(
        default_factory=lambda: dict(DEFAULT_MODEL_RATES)
    )

    NEBIUS_REASONING_BY_PURPOSE: dict[str, bool] = Field(
        default_factory=lambda: dict(DEFAULT_REASONING_BY_PURPOSE)
    )

    # Rate limits and network settings. See ``agentbu.limits.AppLimits``.
    RATE_LIMIT_CAPTURES_PER_HOUR: int = Field(default=30, ge=1)
    RATE_LIMIT_GENERATIONS_PER_HOUR: int = Field(default=30, ge=1)
    CORS_ALLOWED_ORIGINS: str = ""
    # Photos.
    PHOTO_STORE: Literal["db"] = "db"
    PHOTO_MAX_BYTES: int = Field(default=10_485_760, ge=1)
    PHOTO_MAX_PIXELS: int = Field(default=40_000_000, ge=1)
    PHOTO_NOTE_MAX_CHARS: int = Field(default=2000, ge=1)

    # Public access (lean-base): routes open to strangers. A business is public only when its id is listed here; nothing else is.
    PUBLIC_BUSINESS_IDS: str = ""
    # Secret key of the hash that stands for an address or a business in the limits. Empty closes every public route.
    PUBLIC_IP_HASH_KEY: SecretStr = SecretStr("")
    # ``required``: a public route needs an App Check gate (none configured: closed). ``off`` is for a local database only.
    PUBLIC_APP_CHECK: Literal["required", "off"] = "required"
    # The Firebase project whose App Check tokens public routes accept (its number, not its id). Empty: no gate, routes closed.
    FIREBASE_PROJECT_NUMBER: str = Field(default="", pattern=r"^\d*$")
    # How many hops of X-Forwarded-For the platform's front ends add: the client is the hop that many places from the end.
    PUBLIC_TRUSTED_PROXY_HOPS: int = Field(default=1, ge=1)
    PUBLIC_PER_IP_PER_HOUR: int = Field(default=30, ge=1)
    PUBLIC_PER_BUSINESS_PER_HOUR: int = Field(default=300, ge=1)
    # Cap on the Nebius cost of calls whose purpose starts with ``public_`` (UTC day), on top of NEBIUS_DAILY_COST_CAP_USD.
    NEBIUS_PUBLIC_DAILY_COST_CAP_USD: Decimal = Field(default=Decimal("0.25"), ge=0)
    # Judges' code: only the SHA-256 hashes (hex, comma separated) are read from the settings; the code is never in the repository.
    JUDGES_CODE_HASHES: SecretStr = SecretStr("")
    # Cap on the Nebius cost of live work done with a judges' code (UTC day), on top of NEBIUS_DAILY_COST_CAP_USD.
    NEBIUS_JUDGES_DAILY_COST_CAP_USD: Decimal = Field(default=Decimal("0.5"), ge=0)
    # Wrong judges' codes tried per address per sliding hour; after that the address is refused (429), even with the right code.
    JUDGES_GUESSES_PER_HOUR: int = Field(default=10, ge=1)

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
    """Return the process-wide Settings instance.

    A missing or invalid setting stops the start with its name (never its value) and says where the settings file
    was looked for.
    """
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        names = sorted({str(e["loc"][0]) for e in exc.errors() if e.get("loc")})
        raise RuntimeError(
            f"missing or invalid settings: {', '.join(names) or 'unknown'}; {describe_env_file()}"
        ) from None
