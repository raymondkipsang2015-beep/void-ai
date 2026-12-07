"""Tests for AI provider abstraction, key protection, error handling, and fallback."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch
import httpx
import pytest

from void_ai.config.settings import AppSettings
from void_ai.providers.base import (
    AIRequest,
    AIResponse,
    AuthenticationError,
    ProviderUnavailableError,
    RateLimitError,
    TimeoutError,
)
from void_ai.providers.gemini import GeminiProvider
from void_ai.providers.openai import OpenAIProvider
from void_ai.providers.openai_compatible import OpenAICompatibleProvider
from void_ai.providers.provider_manager import ProviderManager
from void_ai.security.secrets import mask_secret, secrets


def test_api_key_masking() -> None:
    assert mask_secret("") == "<not configured>"
    assert mask_secret("short") == "********"
    assert mask_secret("AIzaSyB1234567890abcdef") == "AIza...cdef"
    assert mask_secret("sk-proj-1234567890abcdefghijkl") == "sk-p...ijkl"


def test_gemini_missing_key_raises_auth_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    secrets.clear()
    provider = GeminiProvider(api_key="")
    req = AIRequest(messages=[{"role": "user", "content": "Hi"}], model="gemini-1.5-flash")
    with pytest.raises(AuthenticationError):
        provider.generate_response(req)


@patch("httpx.Client.post")
def test_gemini_successful_response(mock_post: MagicMock) -> None:
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "candidates": [
            {
                "content": {"parts": [{"text": "Hello from mocked Gemini!"}]},
                "finishReason": "STOP",
            }
        ],
        "usageMetadata": {"totalTokenCount": 42},
    }
    mock_post.return_value = mock_response

    provider = GeminiProvider(api_key="mock-key-123456")
    req = AIRequest(messages=[{"role": "user", "content": "Test prompt"}], model="gemini-1.5-flash")
    resp = provider.generate_response(req)

    assert resp.content == "Hello from mocked Gemini!"
    assert resp.provider == "gemini"
    assert resp.tokens_used == 42
    assert resp.finish_reason == "STOP"


@patch("httpx.Client.post")
def test_openai_rate_limit_error(mock_post: MagicMock) -> None:
    mock_response = MagicMock()
    mock_response.status_code = 429
    mock_response.json.return_value = {"error": {"message": "Rate limit reached."}}
    mock_post.return_value = mock_response

    provider = OpenAIProvider(api_key="sk-mock-key-123456")
    req = AIRequest(messages=[{"role": "user", "content": "Test"}], model="gpt-4o-mini")
    with pytest.raises(RateLimitError):
        provider.generate_response(req)


@patch("httpx.Client.post")
def test_provider_manager_fallback(mock_post: MagicMock) -> None:
    # Set up settings with primary=gemini, fallback=openai
    settings = AppSettings(
        active_provider="gemini",
        active_model="gemini-1.5-flash",
    )
    settings.providers["gemini"].fallback_provider = "openai"

    manager = ProviderManager(settings)

    # First call (gemini) returns 500 server outage
    err_resp = MagicMock()
    err_resp.status_code = 500
    err_resp.json.return_value = {"error": {"message": "Gemini server down"}}

    # Second call (openai fallback) succeeds
    success_resp = MagicMock()
    success_resp.status_code = 200
    success_resp.json.return_value = {
        "choices": [{"message": {"content": "Fallback response from OpenAI!"}, "finish_reason": "stop"}],
        "usage": {"total_tokens": 30},
    }

    mock_post.side_effect = [err_resp, success_resp]

    # Provide mock keys
    secrets.set_secret("GEMINI_API_KEY", "mock-gemini-key")
    secrets.set_secret("OPENAI_API_KEY", "mock-openai-key")

    req = AIRequest(messages=[{"role": "user", "content": "Trigger fallback"}], model="gemini-1.5-flash")
    result = manager.execute_with_fallback(req)

    assert result.content == "Fallback response from OpenAI!"
    assert result.provider == "openai"
    assert result.metadata.get("used_fallback") is True
