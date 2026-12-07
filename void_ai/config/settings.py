"""Centralized application configuration and persistence.

Validates settings at startup, manages defaults, and persists user preferences
to local storage without leaking secrets.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, field_validator

from void_ai.config.environment import find_project_root
from void_ai.security.secrets import secrets


class ProviderConfig(BaseModel):
    """Configuration for an individual AI provider."""
    provider_type: str = Field(..., description="Provider type: gemini, openai, openai_compatible")
    endpoint: Optional[str] = Field(None, description="API endpoint (for openai_compatible)")
    model: str = Field(..., description="Target model name")
    timeout_seconds: int = Field(60, ge=5, le=300)
    max_output_tokens: int = Field(4096, ge=128, le=32768)
    streaming_enabled: bool = Field(True)
    fallback_provider: Optional[str] = Field(None, description="Optional secondary provider on failure")


class AppSettings(BaseModel):
    """Global configuration settings for VOID AI."""
    app_name: str = Field("VOID AI")
    app_version: str = Field("0.1.0")

    # Directory and database locations
    data_dir: str = Field("data")
    db_filename: str = Field("void_ai.db")
    knowledge_db_filename: str = Field("void_knowledge.db")
    logs_dir: str = Field("logs")

    # Active provider selection
    active_provider: str = Field("gemini", description="Currently active AI provider")
    active_model: str = Field("gemini-1.5-flash", description="Currently selected AI model")

    # Execution parameters
    request_timeout: int = Field(60, ge=5, le=300)
    max_output_tokens: int = Field(4096, ge=128, le=32768)
    streaming_enabled: bool = Field(True)

    # UI and system
    theme: str = Field("dark", description="UI theme: dark")
    logging_level: str = Field("INFO", description="DEBUG, INFO, WARNING, ERROR")
    max_history_turns: int = Field(30, ge=1, le=100)
    background_workers: int = Field(4, ge=1, le=16)

    # Provider-specific configurations
    providers: dict[str, ProviderConfig] = Field(
        default_factory=lambda: {
            "gemini": ProviderConfig(
                provider_type="gemini",
                model="gemini-1.5-flash",
                timeout_seconds=60,
                max_output_tokens=4096,
                streaming_enabled=True,
            ),
            "openai": ProviderConfig(
                provider_type="openai",
                model="gpt-4o-mini",
                timeout_seconds=60,
                max_output_tokens=4096,
                streaming_enabled=True,
            ),
            "openai_compatible": ProviderConfig(
                provider_type="openai_compatible",
                endpoint="http://localhost:11434/v1",
                model="llama3",
                timeout_seconds=60,
                max_output_tokens=4096,
                streaming_enabled=True,
            ),
        }
    )

    @field_validator("logging_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in valid:
            raise ValueError(f"Invalid logging_level '{v}'. Must be one of {valid}")
        return upper

    @property
    def database_path(self) -> Path:
        """Absolute or resolved path to the primary SQLite database."""
        root = find_project_root()
        d_path = root / self.data_dir
        d_path.mkdir(parents=True, exist_ok=True)
        return d_path / self.db_filename

    @property
    def knowledge_database_path(self) -> Path:
        """Absolute or resolved path to the dedicated General Knowledge SQLite database."""
        root = find_project_root()
        d_path = root / self.data_dir
        d_path.mkdir(parents=True, exist_ok=True)
        return d_path / self.knowledge_db_filename

    @property
    def log_file_path(self) -> Path:
        """Absolute path to the primary log file."""
        root = find_project_root()
        l_path = root / self.logs_dir
        l_path.mkdir(parents=True, exist_ok=True)
        return l_path / "void_ai.log"


_CURRENT_SETTINGS: Optional[AppSettings] = None


def get_config_file_path() -> Path:
    """Return path to saved settings file (data/config.json)."""
    root = find_project_root()
    return root / "data" / "config.json"


def load_settings() -> AppSettings:
    """Load settings from config.json or create defaults."""
    global _CURRENT_SETTINGS
    cfg_path = get_config_file_path()

    if cfg_path.exists():
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            _CURRENT_SETTINGS = AppSettings(**data)
            return _CURRENT_SETTINGS
        except Exception:
            # Fall back to defaults on corrupt config file
            pass

    _CURRENT_SETTINGS = AppSettings()
    return _CURRENT_SETTINGS


def save_settings(settings: AppSettings) -> None:
    """Persist settings to data/config.json."""
    global _CURRENT_SETTINGS
    _CURRENT_SETTINGS = settings
    cfg_path = get_config_file_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)

    # Dump settings as dict without any API keys
    data = settings.model_dump()
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_settings() -> AppSettings:
    """Get active global settings instance."""
    global _CURRENT_SETTINGS
    if _CURRENT_SETTINGS is None:
        _CURRENT_SETTINGS = load_settings()
    return _CURRENT_SETTINGS


def update_settings(**kwargs: Any) -> AppSettings:
    """Update settings in place and save."""
    current = get_settings()
    data = current.model_dump()
    data.update(kwargs)
    new_settings = AppSettings(**data)
    save_settings(new_settings)
    return new_settings
