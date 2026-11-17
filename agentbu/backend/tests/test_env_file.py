"""Where the settings file is looked for, and the message when it is not there."""
from __future__ import annotations

import pytest

from agentbu import config


def test_the_default_is_the_env_file_of_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENTBU_ENV_FILE", raising=False)
    monkeypatch.chdir(tmp_path)
    assert config.env_file_path() == tmp_path / ".env"


def test_the_variable_overrides_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTBU_ENV_FILE", str(tmp_path / "elsewhere.env"))
    assert config.env_file_path() == tmp_path / "elsewhere.env"


def test_the_message_says_where_it_looked_and_why(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENTBU_ENV_FILE", raising=False)
    monkeypatch.chdir(tmp_path)
    message = config.describe_env_file()
    assert str(tmp_path / ".env") in message
    assert "AGENTBU_ENV_FILE" in message and "working directory" in message


def test_the_message_for_an_explicit_missing_file_names_it(tmp_path, monkeypatch):
    target = tmp_path / "nope.env"
    monkeypatch.setenv("AGENTBU_ENV_FILE", str(target))
    assert str(target) in config.describe_env_file()


def test_the_message_for_an_existing_file_does_not_print_its_contents(tmp_path, monkeypatch):
    target = tmp_path / "real.env"
    target.write_text("DATABASE_URL=postgresql+asyncpg://user:SECRET@h/db\n", encoding="utf-8")
    monkeypatch.setenv("AGENTBU_ENV_FILE", str(target))
    message = config.describe_env_file()
    assert str(target) in message and "SECRET" not in message


def test_missing_settings_name_the_variables_not_their_values_and_the_file(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENTBU_ENV_FILE", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / "absent.env")
    monkeypatch.setattr(config.Settings, "model_config", {**config.Settings.model_config, "env_file": None})
    for name in ("DATABASE_URL", "NEBIUS_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NEBIUS_TIMEOUT_S", "not-a-number-SECRETVALUE")
    config.get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError) as err:
            config.get_settings()
    finally:
        config.get_settings.cache_clear()
    text = str(err.value)
    assert "DATABASE_URL" in text and "NEBIUS_API_KEY" in text and "NEBIUS_TIMEOUT_S" in text
    assert "SECRETVALUE" not in text
    assert "AGENTBU_ENV_FILE" in text
