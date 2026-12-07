"""Secure secret management and key protection for VOID AI.

Ensures API keys are never exposed in logs, error messages, conversation
history, or plain diagnostic reports.
"""

from __future__ import annotations

import os
import re
from typing import Optional


def mask_secret(secret: Optional[str], visible_prefix: int = 4, visible_suffix: int = 4) -> str:
    """Mask a secret key for display purposes while keeping identifying bounds."""
    if not secret:
        return "<not configured>"
    secret = secret.strip()
    if len(secret) <= (visible_prefix + visible_suffix + 2):
        return "********"
    prefix = secret[:visible_prefix]
    suffix = secret[-visible_suffix:]
    return f"{prefix}...{suffix}"


class SecretManager:
    """In-memory secret container preventing accidental serialization or leaks."""

    def __init__(self) -> None:
        self._secrets: dict[str, str] = {}
        # Precompile common API key patterns for redaction
        self._patterns = [
            re.compile(r"AIza[0-9A-Za-z-_]{35}"),  # Google API key
            re.compile(r"sk-[a-zA-Z0-9_-]{20,}"),  # OpenAI standard key
            re.compile(r"Bearer\s+([a-zA-Z0-9_\-\.]{15,})"),  # Auth headers
        ]

    def set_secret(self, key_name: str, secret_value: str) -> None:
        """Store a secret in memory."""
        if secret_value:
            self._secrets[key_name.strip().upper()] = secret_value.strip()

    def get_secret(self, key_name: str, fallback_env: Optional[str] = None) -> Optional[str]:
        """Retrieve a secret by name, optionally falling back to environment variable."""
        normalized = key_name.strip().upper()
        if normalized in self._secrets:
            return self._secrets[normalized]
        if fallback_env and fallback_env in os.environ:
            return os.environ[fallback_env]
        if normalized in os.environ:
            return os.environ[normalized]
        return None

    def has_secret(self, key_name: str, fallback_env: Optional[str] = None) -> bool:
        """Check if a secret is available."""
        val = self.get_secret(key_name, fallback_env)
        return bool(val and val.strip())

    def sanitize_text(self, text: str) -> str:
        """Scrub all known secrets and detected token patterns from text."""
        if not text:
            return text

        sanitized = text
        # Redact registered secret values
        for secret in self._secrets.values():
            if secret and len(secret) > 4:
                sanitized = sanitized.replace(secret, "[REDACTED_API_KEY]")

        # Redact regex matches
        for pattern in self._patterns:
            sanitized = pattern.sub("[REDACTED_TOKEN]", sanitized)

        return sanitized

    def clear(self) -> None:
        """Clear all in-memory secrets."""
        self._secrets.clear()


# Global secret manager singleton
secrets = SecretManager()
