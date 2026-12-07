"""OpenAI API provider implementation for VOID AI."""

from __future__ import annotations

import json
import time
from typing import Generator, List, Optional
import httpx

from void_ai.diagnostics.logging_config import get_logger
from void_ai.providers.base import (
    AIChunkResponse,
    AIRequest,
    AIResponse,
    AuthenticationError,
    BaseAIProvider,
    NetworkError,
    ProviderError,
    ProviderHealth,
    ProviderUnavailableError,
    RateLimitError,
    TimeoutError,
)
from void_ai.security.secrets import secrets

logger = get_logger("providers.openai")

OPENAI_BASE_URL = "https://api.openai.com/v1"


class OpenAIProvider(BaseAIProvider):
    """Integrates with OpenAI API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        default_model: str = "gpt-4o-mini",
        timeout: int = 60,
    ) -> None:
        super().__init__(name="openai")
        if api_key:
            secrets.set_secret("OPENAI_API_KEY", api_key)
        self.default_model = default_model
        self.timeout = timeout

    @property
    def api_key(self) -> Optional[str]:
        return secrets.get_secret("OPENAI_API_KEY", fallback_env="OPENAI_API_KEY")

    def validate_config(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    def list_models(self) -> list[str]:
        return [
            "gpt-4o-mini",
            "gpt-4o",
            "gpt-3.5-turbo",
            "o1-mini",
        ]

    def check_connection(self) -> ProviderHealth:
        if not self.validate_config():
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message="OPENAI_API_KEY is not configured.",
            )

        start_time = time.time()
        url = f"{OPENAI_BASE_URL}/models"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            with httpx.Client(timeout=10.0) as client:
                res = client.get(url, headers=headers)
                latency = (time.time() - start_time) * 1000

                if res.status_code == 200:
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=True,
                        model=self.default_model,
                        latency_ms=round(latency, 2),
                        status_message="Connected successfully to OpenAI API.",
                    )
                elif res.status_code == 401:
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=False,
                        model=self.default_model,
                        status_message="Authentication failed: invalid OpenAI API key.",
                    )
                else:
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=False,
                        model=self.default_model,
                        status_message=f"OpenAI API returned HTTP {res.status_code}.",
                    )
        except httpx.TimeoutException:
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message="Connection timed out while reaching OpenAI API.",
            )
        except Exception as e:
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message=f"Connection check failed: {str(e)}",
            )

    def generate_response(self, request: AIRequest) -> AIResponse:
        if not self.validate_config():
            raise AuthenticationError("OpenAI API key is missing or not configured.", self.name)

        model = request.model or self.default_model
        url = f"{OPENAI_BASE_URL}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": model,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "stream": False,
        }

        start_time = time.time()
        try:
            with httpx.Client(timeout=float(self.timeout)) as client:
                resp = client.post(url, json=payload, headers=headers)
                latency = (time.time() - start_time) * 1000

                if resp.status_code == 200:
                    data = resp.json()
                    choices = data.get("choices", [])
                    if not choices:
                        return AIResponse(
                            content="<empty response>",
                            provider=self.name,
                            model=model,
                            latency_ms=latency,
                        )

                    message = choices[0].get("message", {})
                    content = message.get("content", "")
                    finish_reason = choices[0].get("finish_reason")
                    usage = data.get("usage", {})
                    tokens = usage.get("total_tokens")

                    return AIResponse(
                        content=content,
                        provider=self.name,
                        model=model,
                        tokens_used=tokens,
                        finish_reason=finish_reason,
                        latency_ms=round(latency, 2),
                        metadata={"usage": usage},
                    )

                self._handle_http_error(resp)

        except httpx.TimeoutException as e:
            raise TimeoutError(f"OpenAI request timed out after {self.timeout}s: {e}", self.name)
        except httpx.NetworkError as e:
            raise NetworkError(f"OpenAI network error: {e}", self.name)

        raise ProviderError("Unexpected failure communicating with OpenAI.", self.name)

    def stream_response(self, request: AIRequest) -> Generator[AIChunkResponse, None, None]:
        if not self.validate_config():
            raise AuthenticationError("OpenAI API key is missing or not configured.", self.name)

        model = request.model or self.default_model
        url = f"{OPENAI_BASE_URL}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": model,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "stream": True,
        }

        try:
            with httpx.Client(timeout=float(self.timeout)) as client:
                with client.stream("POST", url, json=payload, headers=headers) as response:
                    if response.status_code != 200:
                        response.read()
                        self._handle_http_error(response)

                    for line in response.iter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        chunk_str = line[6:].strip()
                        if chunk_str == "[DONE]":
                            yield AIChunkResponse(delta_text="", is_final=True)
                            break
                        try:
                            chunk_data = json.loads(chunk_str)
                            choices = chunk_data.get("choices", [])
                            if choices:
                                delta = choices[0].get("delta", {})
                                text = delta.get("content", "")
                                finish = choices[0].get("finish_reason")
                                yield AIChunkResponse(
                                    delta_text=text,
                                    is_final=bool(finish),
                                    finish_reason=finish,
                                )
                        except json.JSONDecodeError:
                            continue

        except httpx.TimeoutException as e:
            raise TimeoutError(f"OpenAI streaming request timed out: {e}", self.name)
        except httpx.NetworkError as e:
            raise NetworkError(f"OpenAI network error during stream: {e}", self.name)

    def _handle_http_error(self, response: httpx.Response) -> None:
        status = response.status_code
        try:
            err_data = response.json()
            err_msg = err_data.get("error", {}).get("message", response.text)
        except Exception:
            err_msg = response.text

        if status == 401:
            raise AuthenticationError(f"OpenAI authentication failed: {err_msg}", self.name)
        elif status == 429:
            raise RateLimitError(f"OpenAI rate limit exceeded: {err_msg}", self.name)
        elif status >= 500:
            raise ProviderUnavailableError(f"OpenAI service unavailable (HTTP {status}): {err_msg}", self.name)
        else:
            raise ProviderError(f"OpenAI error (HTTP {status}): {err_msg}", self.name)
