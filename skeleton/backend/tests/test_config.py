"""Unit tests for contentbu.config.Settings (never touch the real .env)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from contentbu.config import ENV_FILE, Settings

ALL_VARS = [
    "DATABASE_URL",
    "TEST_DATABASE_URL",
    "NEBIUS_API_KEY",
    "NEBIUS_BASE_URL",
    "NEBIUS_TEXT_MODEL",
    "NEBIUS_FAST_MODEL",
    "NEBIUS_REVIEW_MODEL",
    "NEBIUS_TIMEOUT_S",
    "NEBIUS_MODEL_RATES",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ALL_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@h/db")
    monkeypatch.setenv("NEBIUS_API_KEY", "test-key")


def test_defaults(required: None) -> None:
    s = Settings(_env_file=None)
    assert s.NEBIUS_BASE_URL == "https://api.tokenfactory.nebius.com/v1/"
    assert s.NEBIUS_TEXT_MODEL == "nvidia/nemotron-3-super-120b-a12b"
    assert s.NEBIUS_FAST_MODEL == "nvidia/Nemotron-3_5-Lightning"
    assert s.NEBIUS_TIMEOUT_S == 30
    assert s.TEST_DATABASE_URL is None


def test_default_rates(required: None) -> None:
    s = Settings(_env_file=None)
    big = s.NEBIUS_MODEL_RATES["nvidia/nemotron-3-super-120b-a12b"]
    small = s.NEBIUS_MODEL_RATES["nvidia/Nemotron-3_5-Lightning"]
    assert (big.input_per_1k, big.output_per_1k) == (0.0003, 0.0009)
    assert (small.input_per_1k, small.output_per_1k) == (0.00006, 0.00024)


@pytest.mark.parametrize("missing", ["DATABASE_URL", "NEBIUS_API_KEY"])
def test_required_vars(
    required: None, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.delenv(missing)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    assert missing in str(exc.value)


def test_review_model_falls_back_to_fast(
    required: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Settings(_env_file=None).NEBIUS_REVIEW_MODEL == "nvidia/Nemotron-3_5-Lightning"
    monkeypatch.setenv("NEBIUS_FAST_MODEL", "acme/fast")
    assert Settings(_env_file=None).NEBIUS_REVIEW_MODEL == "acme/fast"
    monkeypatch.setenv("NEBIUS_REVIEW_MODEL", "acme/review")
    assert Settings(_env_file=None).NEBIUS_REVIEW_MODEL == "acme/review"


def test_env_overrides_env_file(
    required: None, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "NEBIUS_TEXT_MODEL=from/file\nNEBIUS_FAST_MODEL=fast/file\n"
        "TEST_DATABASE_URL=postgresql+asyncpg://t/test\n"
    )
    s = Settings(_env_file=env_file)
    assert s.NEBIUS_TEXT_MODEL == "from/file"
    assert s.TEST_DATABASE_URL == "postgresql+asyncpg://t/test"

    monkeypatch.setenv("NEBIUS_TEXT_MODEL", "from/env")
    s = Settings(_env_file=env_file)
    assert s.NEBIUS_TEXT_MODEL == "from/env"
    assert s.NEBIUS_FAST_MODEL == "fast/file"


def test_rates_parsed_from_json(
    required: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "NEBIUS_MODEL_RATES",
        '{"m/x":{"input_per_1k":0.1,"output_per_1k":0.2}}',
    )
    monkeypatch.setenv("NEBIUS_TIMEOUT_S", "12")
    s = Settings(_env_file=None)
    assert list(s.NEBIUS_MODEL_RATES) == ["m/x"]
    assert s.NEBIUS_MODEL_RATES["m/x"].output_per_1k == 0.2
    assert s.NEBIUS_TIMEOUT_S == 12


def test_env_file_path_is_package_relative() -> None:
    assert ENV_FILE.name == ".env"
    assert ENV_FILE.parent.name == "backend"
def test_reasoning_defaults_per_purpose(required: None) -> None:
    s = Settings(_env_file=None)
    assert [s.reasoning_enabled(p) for p in ("classification", "idea", "llm_review")] == [False] * 3
    assert s.reasoning_enabled("generation") is True
    assert s.reasoning_enabled("unlisted") is True
def test_reasoning_parsed_from_json(required: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEBIUS_REASONING_BY_PURPOSE", '{"generation": false}')
    s = Settings(_env_file=None)
    assert s.reasoning_enabled("generation") is False
    assert s.reasoning_enabled("classification") is True  # not listed -> on
