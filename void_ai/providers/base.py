"""Base AI Provider interface and unified request/response data contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Generator, List, Optional
from void_ai.security.secrets import secrets


class ProviderError(Exception):
    """Base class for all provider-related errors with automatic key scrubbing."""

    def __init__(self, message: str, provider: str = "unknown") -> None:
        self.provider = provider
        sanitized = secrets.sanitize_text(message)
        super().__init__(sanitized)


class AuthenticationError(ProviderError):
    """Raised when API credentials are missing, rejected, or expired."""
    pass


class RateLimitError(ProviderError):
    """Raised when request quota or rate limits are exceeded."""
    pass


class TimeoutError(ProviderError):
    """Raised when an API request exceeds the configured timeout."""
    pass


class NetworkError(ProviderError):
    """Raised when network connectivity fails or host is unreachable."""
    pass


class ProviderUnavailableError(ProviderError):
    """Raised when the upstream service returns a 5xx error or outage."""
    pass


@dataclass
class ProviderHealth:
    """Diagnostic outcome of an active provider connection check."""
    provider_name: str
    is_healthy: bool
    model: str
    latency_ms: Optional[float] = None
    status_message: str = "Operational"
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class AIRequest:
    """Unified payload format passed into any AI provider."""
    messages: list[dict[str, str]]
    model: str
    max_tokens: int = 4096
    temperature: float = 0.7
    stream: bool = False
    system_instruction: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AIResponse:
    """Unified response returned by any AI provider."""
    content: str
    provider: str
    model: str
    tokens_used: Optional[int] = None
    finish_reason: Optional[str] = None
    latency_ms: Optional[float] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AIChunkResponse:
    """Incremental chunk yielded during streaming inference."""
    delta_text: str
    is_final: bool = False
    finish_reason: Optional[str] = None
    tokens_used: Optional[int] = None
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseAIProvider(ABC):
    """Abstract base class that all VOID AI providers must implement."""

    def __init__(self, name: str) -> None:
        self.name = name

    @abstractmethod
    def validate_config(self) -> bool:
        """Validate whether this provider has necessary configuration and credentials."""
        pass

    @abstractmethod
    def check_connection(self) -> ProviderHealth:
        """Perform a live lightweight ping/check to test API connectivity."""
        pass

    @abstractmethod
    def list_models(self) -> list[str]:
        """Return list of supported or configured models for this provider."""
        pass

    @abstractmethod
    def generate_response(self, request: AIRequest) -> AIResponse:
        """Generate a complete non-streaming response."""
        pass

    @abstractmethod
    def stream_response(self, request: AIRequest) -> Generator[AIChunkResponse, None, None]:
        """Generate a streaming response yielding incremental text chunks."""
        pass
