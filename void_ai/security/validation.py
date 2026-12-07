"""Input validation utilities for VOID AI.

Protects against injection, invalid identifiers, malformed URLs, and excessively
sized payloads.
"""

from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlparse


class ValidationError(ValueError):
    """Raised when user or configuration input fails validation."""
    pass


class InputValidator:
    """Validates user and system inputs across application boundaries."""

    # Allowed identifier characters (alphanumeric, dash, underscore)
    ID_PATTERN = re.compile(r"^[a-zA-Z0-9_\-\.]{1,64}$")

    @classmethod
    def validate_identifier(cls, value: str, field_name: str = "identifier") -> str:
        """Validate an ID string."""
        if not value or not isinstance(value, str):
            raise ValidationError(f"{field_name} must be a non-empty string.")
        stripped = value.strip()
        if not cls.ID_PATTERN.match(stripped):
            raise ValidationError(
                f"{field_name} contains invalid characters. Use alphanumeric, dashes, dots, or underscores."
            )
        return stripped

    @classmethod
    def validate_message_content(cls, content: str, max_chars: int = 100_000) -> str:
        """Validate chat message content."""
        if not isinstance(content, str):
            raise ValidationError("Message content must be text.")
        stripped = content.strip()
        if not stripped:
            raise ValidationError("Message content cannot be empty.")
        if len(stripped) > max_chars:
            raise ValidationError(
                f"Message content exceeds maximum allowed length of {max_chars} characters."
            )
        return stripped

    @classmethod
    def validate_url(cls, url: str, field_name: str = "Endpoint URL") -> str:
        """Validate an HTTP/HTTPS URL for API endpoints."""
        if not url or not isinstance(url, str):
            raise ValidationError(f"{field_name} cannot be empty.")
        stripped = url.strip()
        parsed = urlparse(stripped)
        if parsed.scheme not in ("http", "https"):
            raise ValidationError(f"{field_name} must use http or https scheme.")
        if not parsed.netloc:
            raise ValidationError(f"{field_name} is missing a host address.")
        return stripped

    @classmethod
    def sanitize_title(cls, title: str, max_length: int = 100) -> str:
        """Sanitize a conversation or document title."""
        if not title:
            return "New Conversation"
        cleaned = re.sub(r"[\r\n\t]+", " ", title).strip()
        if len(cleaned) > max_length:
            return cleaned[: max_length - 3] + "..."
        return cleaned or "New Conversation"
