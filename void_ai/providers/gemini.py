"""Google Gemini API provider implementation for VOID AI."""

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

logger = get_logger("providers.gemini")

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider(BaseAIProvider):
    """Integrates with Google Gemini API using REST endpoints."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        default_model: str = "gemini-1.5-flash",
        timeout: int = 60,
    ) -> None:
        super().__init__(name="gemini")
        if api_key:
            secrets.set_secret("GEMINI_API_KEY", api_key)
        self.default_model = default_model
        self.timeout = timeout

    @property
    def api_key(self) -> Optional[str]:
        return secrets.get_secret("GEMINI_API_KEY", fallback_env="GEMINI_API_KEY")

    def validate_config(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    def list_models(self) -> list[str]:
        return [
            "gemini-1.5-flash",
            "gemini-1.5-pro",
            "gemini-2.0-flash-exp",
            "gemini-1.0-pro",
        ]

    def check_connection(self) -> ProviderHealth:
        if not self.validate_config():
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message="GEMINI_API_KEY is not configured.",
            )

        start_time = time.time()
        url = f"{GEMINI_BASE_URL}/models/{self.default_model}?key={self.api_key}"
        try:
            with httpx.Client(timeout=10.0) as client:
                res = client.get(url)
                latency = (time.time() - start_time) * 1000

                if res.status_code == 200:
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=True,
                        model=self.default_model,
                        latency_ms=round(latency, 2),
                        status_message="Connected successfully to Google Gemini.",
                    )
                elif res.status_code in (401, 403):
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=False,
                        model=self.default_model,
                        status_message="Authentication failed: invalid or restricted Gemini API key.",
                    )
                else:
                    return ProviderHealth(
                        provider_name=self.name,
                        is_healthy=False,
                        model=self.default_model,
                        status_message=f"Gemini API returned HTTP {res.status_code}.",
                    )
        except httpx.TimeoutException:
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message="Connection timed out while reaching Gemini API.",
            )
        except Exception as e:
            return ProviderHealth(
                provider_name=self.name,
                is_healthy=False,
                model=self.default_model,
                status_message=f"Connection check failed: {str(e)}",
            )

    def _convert_messages(self, messages: list[dict[str, str]]) -> tuple[list[dict], Optional[dict]]:
        """Convert standard messages format into Gemini contents format."""
        contents: list[dict] = []
        system_instruction: Optional[dict] = None

        for msg in messages:
            role = msg.get("role", "user").lower()
            text = msg.get("content", "")
            if role == "system":
                system_instruction = {"parts": [{"text": text}]}
            elif role in ("assistant", "model"):
                contents.append({"role": "model", "parts": [{"text": text}]})
            else:
                contents.append({"role": "user", "parts": [{"text": text}]})

        # Gemini requires contents not to be empty
        if not contents:
            contents.append({"role": "user", "parts": [{"text": "Hello"}]})

        return contents, system_instruction

    def generate_response(self, request: AIRequest) -> AIResponse:
        if not self.validate_config():
            raise AuthenticationError("Gemini API key is missing or not configured.", self.name)

        model = request.model or self.default_model
        url = f"{GEMINI_BASE_URL}/models/{model}:generateContent?key={self.api_key}"

        contents, sys_instruction = self._convert_messages(request.messages)
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": request.max_tokens,
                "temperature": request.temperature,
            },
        }
        if sys_instruction:
            payload["systemInstruction"] = sys_instruction

        start_time = time.time()
        try:
            with httpx.Client(timeout=float(self.timeout)) as client:
                resp = client.post(url, json=payload)
                latency = (time.time() - start_time) * 1000

                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get("candidates", [])
                    if not candidates:
                        return AIResponse(
                            content="<empty response from model>",
                            provider=self.name,
                            model=model,
                            latency_ms=latency,
                        )

                    text_parts = []
                    finish_reason = candidates[0].get("finishReason")
                    for part in candidates[0].get("content", {}).get("parts", []):
                        if "text" in part:
                            text_parts.append(part["text"])

                    usage = data.get("usageMetadata", {})
                    tokens = usage.get("totalTokenCount")

                    return AIResponse(
                        content="".join(text_parts),
                        provider=self.name,
                        model=model,
                        tokens_used=tokens,
                        finish_reason=finish_reason,
                        latency_ms=round(latency, 2),
                        metadata={"usage": usage},
                    )

                self._handle_http_error(resp)

        except httpx.TimeoutException as e:
            raise TimeoutError(f"Gemini request timed out after {self.timeout}s: {e}", self.name)
        except httpx.NetworkError as e:
            raise NetworkError(f"Gemini network error: {e}", self.name)

        raise ProviderError("Unexpected failure communicating with Gemini.", self.name)

    def stream_response(self, request: AIRequest) -> Generator[AIChunkResponse, None, None]:
        if not self.validate_config():
            raise AuthenticationError("Gemini API key is missing or not configured.", self.name)

        model = request.model or self.default_model
        url = f"{GEMINI_BASE_URL}/models/{model}:streamGenerateContent?alt=sse&key={self.api_key}"

        contents, sys_instruction = self._convert_messages(request.messages)
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": request.max_tokens,
                "temperature": request.temperature,
            },
        }
        if sys_instruction:
            payload["systemInstruction"] = sys_instruction

        try:
            with httpx.Client(timeout=float(self.timeout)) as client:
                with client.stream("POST", url, json=payload) as response:
                    if response.status_code != 200:
                        response.read()
                        self._handle_http_error(response)

                    for line in response.iter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        json_str = line[6:].strip()
                        if not json_str:
                            continue
                        try:
                            chunk_data = json.loads(json_str)
                            candidates = chunk_data.get("candidates", [])
                            if candidates:
                                cand = candidates[0]
                                parts = cand.get("content", {}).get("parts", [])
                                text = "".join(p.get("text", "") for p in parts)
                                finish = cand.get("finishReason")
                                usage = chunk_data.get("usageMetadata", {})
                                is_done = bool(finish)
                                yield AIChunkResponse(
                                    delta_text=text,
                                    is_final=is_done,
                                    finish_reason=finish,
                                    tokens_used=usage.get("totalTokenCount"),
                                )
                        except json.JSONDecodeError:
                            continue

        except httpx.TimeoutException as e:
            raise TimeoutError(f"Gemini streaming request timed out: {e}", self.name)
        except httpx.NetworkError as e:
            raise NetworkError(f"Gemini network error during stream: {e}", self.name)

    def _handle_http_error(self, response: httpx.Response) -> None:
        """Classify HTTP errors with sanitized messages."""
        status = response.status_code
        try:
            err_data = response.json()
            err_msg = err_data.get("error", {}).get("message", response.text)
        except Exception:
            err_msg = response.text

        if status in (401, 403):
            raise AuthenticationError(f"Gemini authentication failed: {err_msg}", self.name)
        elif status == 429:
            raise RateLimitError(f"Gemini rate limit exceeded: {err_msg}", self.name)
        elif status >= 500:
            raise ProviderUnavailableError(f"Gemini service unavailable (HTTP {status}): {err_msg}", self.name)
        else:
            raise ProviderError(f"Gemini error (HTTP {status}): {err_msg}", self.name)
