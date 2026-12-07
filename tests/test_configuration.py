"""Tests for configuration management and settings validation."""

from __future__ import annotations

import tempfile
from pathlib import Path
import pytest
from pydantic import ValidationError

from void_ai.config.settings import AppSettings, ProviderConfig, load_settings, save_settings


def test_default_settings() -> None:
    settings = AppSettings()
    assert settings.app_name == "VOID AI"
    assert settings.app_version == "0.1.0"
    assert settings.active_provider == "gemini"
    assert settings.active_model == "gemini-1.5-flash"
    assert "gemini" in settings.providers
    assert "openai" in settings.providers
    assert "openai_compatible" in settings.providers


def test_invalid_logging_level_raises() -> None:
    with pytest.raises(ValidationError):
        AppSettings(logging_level="INVALID_LEVEL")


def test_invalid_timeout_range_raises() -> None:
    with pytest.raises(ValidationError):
        AppSettings(request_timeout=2)  # Minimum is 5


def test_settings_persistence(tmp_path: Path) -> None:
    settings = AppSettings(
        active_provider="openai",
        active_model="gpt-4o",
        request_timeout=90,
    )
    # Save settings to temp json
    target = tmp_path / "test_config.json"
    import json

    with open(target, "w", encoding="utf-8") as f:
        json.dump(settings.model_dump(), f)

    with open(target, "r", encoding="utf-8") as f:
        loaded_data = json.load(f)

    reloaded = AppSettings(**loaded_data)
    assert reloaded.active_provider == "openai"
    assert reloaded.active_model == "gpt-4o"
    assert reloaded.request_timeout == 90
