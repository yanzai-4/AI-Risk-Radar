"""Tests for typed settings: env prefixes, secret handling and validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from risk_radar.core.config import LogSettings, MySQLSettings, OpenAISettings, SnapshotSettings


def test_blank_openai_key_means_disabled() -> None:
    """An empty/whitespace key must not enable the LLM."""
    assert not OpenAISettings(_env_file=None, api_key="   ").enabled


def test_openai_key_read_from_standard_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    """The key comes from OPENAI_API_KEY and is hidden in repr."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    settings = OpenAISettings(_env_file=None)
    assert settings.enabled
    assert settings.api_key is not None
    assert settings.api_key.get_secret_value() == "sk-test-123"
    assert "sk-test-123" not in repr(settings)


def test_default_model_is_fixed() -> None:
    """The project uses one fixed model."""
    assert OpenAISettings(_env_file=None).model == "gpt-6.2-sol"


def test_group_prefix_is_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    """RR_MYSQL_* variables configure MySQLSettings."""
    monkeypatch.setenv("RR_MYSQL_PORT", "4000")
    assert MySQLSettings(_env_file=None).port == 4000


def test_invalid_log_level_rejected() -> None:
    """Unknown log levels fail validation."""
    with pytest.raises(ValidationError):
        LogSettings(_env_file=None, level="LOUD")


def test_snapshot_id_must_be_a_timestamp() -> None:
    """Snapshot ids are 14-digit timestamps."""
    with pytest.raises(ValidationError):
        SnapshotSettings(_env_file=None, id="latest")


def test_settings_are_immutable() -> None:
    """Settings objects are frozen."""
    settings = MySQLSettings(_env_file=None)
    with pytest.raises(ValidationError):
        settings.port = 1  # type: ignore[misc]
