"""OpenAI-compatible generic provider implementation for VOID AI.

Supports local and remote OpenAI-compatible endpoints (Ollama, vLLM, LocalAI,
OpenRouter, LM Studio, etc.) with feature fallback detection.
"""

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

logger = get_logger("providers.openai_compatible")


class OpenAICompatibleProvider(BaseAIProvider):
    """Integrates with any OpenAI-compatible API endpoint."""

    def __init__(
        self,
        endpoint: str = "http://localhost:11434/v1",
        api_key: Optional[str] = None,
        default_model: str = "llama3",
        timeout: int = 60,
    ) -> None:
        super().__init__(name="openai_compatible")
        self.endpoint = endpoint.rstrip("/")
        if api_key:
            secrets.set_secret("OPENAI_COMPATIBLE_API_KEY", api_key)
        self.default_model = default_model
        self.timeout = timeout

    @property
    def api_key(self) -> Optional[str]:
        return secrets.get_secret("OPENAI_COMPATIBLE_API_KEY", fallback_env="OPENAI_COMPATIBLE_API_KEY")

    def validate_config(self) -> bool:
        # Many local endpoints (like Ollama or LocalAI) don't require an API key
        return bool(self.endpoint and self.endpoint.startswith("http"))

    def list_models(self) -> list[str]:
        # Attempt to retrieve model list from /models if reachable
        try:
            headers = {}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            with httpx.Client(timeout=5.0) as client:
                res = client.get(f"{self.endpoint}/models", headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    models = [m.get("id") for m in data.get("data", []) if "id" in m]
                    if models:
                        return models
        except Exception:
            pass
        return [self.default_model]

    def check_connection(self) -> ProviderHealth:
        if not self.validate_config():
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message="Endpoint URL is not properly configured.",
            )

        start_time = time.time()
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            with httpx.Client(timeout=8.0) as client:
                res = client.get(f"{self.endpoint}/models", headers=headers)
                latency = (time.time() - start_time) * 1000
                if res.status_code == 200:
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=True,
                        model=self.default_model,
                        latency_ms=round(latency, 2),
                        status_message=f"Connected to compatible endpoint ({self.endpoint}).",
                    )
                elif res.status_code == 401:
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=False,
                        model=self.default_model,
                        status_message="Authentication failed on custom endpoint.",
                    )
                else:
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=False,
                        model=self.default_model,
                        status_message=f"Endpoint returned HTTP {res.status_code}.",
                    )
        except httpx.ConnectError:
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message=f"Cannot reach server at {self.endpoint}. Is it running?",
            )
        except httpx.TimeoutException:
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message=f"Connection timed out reaching {self.endpoint}.",
            )
        except Exception as e:
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message=f"Endpoint check error: {str(e)}",
            )

    def generate_response(self, request: AIRequest) -> AIResponse:
        model = request.model or self.default_model
        url = f"{self.endpoint}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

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
            raise TimeoutError(f"Endpoint request timed out after {self.timeout}s: {e}", self.name)
        except httpx.NetworkError as e:
            raise NetworkError(f"Endpoint network error: {e}", self.name)

        raise ProviderError("Unexpected failure communicating with custom endpoint.", self.name)

    def stream_response(self, request: AIRequest) -> Generator[AIChunkResponse, None, None]:
        model = request.model or self.default_model
        url = f"{self.endpoint}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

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
                    # If endpoint doesn't support streaming (e.g. 400 or 501), fallback gracefully
                    if response.status_code in (400, 404, 501):
                        response.read()
                        logger.warning(
                            f"Endpoint returned {response.status_code} for streaming; falling back to non-streaming."
                        )
                        full_resp = self.generate_response(request)
                        yield AIChunkResponse(
                            delta_text=full_resp.content,
                            is_final=True,
                            finish_reason=full_resp.finish_reason,
                            tokens_used=full_resp.tokens_used,
                        )
                        return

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
            raise TimeoutError(f"Endpoint streaming timed out: {e}", self.name)
        except httpx.NetworkError as e:
            raise NetworkError(f"Endpoint network error during stream: {e}", self.name)

    def _handle_http_error(self, response: httpx.Response) -> None:
        status = response.status_code
        try:
            err_data = response.json()
            err_msg = err_data.get("error", {}).get("message", response.text)
        except Exception:
            err_msg = response.text

        if status == 401:
            raise AuthenticationError(f"Endpoint authentication failed: {err_msg}", self.name)
        elif status == 429:
            raise RateLimitError(f"Endpoint rate limit exceeded: {err_msg}", self.name)
        elif status >= 500:
            raise ProviderUnavailableError(f"Endpoint service unavailable (HTTP {status}): {err_msg}", self.name)
        else:
            raise ProviderError(f"Endpoint error (HTTP {status}): {err_msg}", self.name)
