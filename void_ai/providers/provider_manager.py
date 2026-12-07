"""Central AI provider manager coordinating provider lifecycle and fallback handling."""

from __future__ import annotations

from typing import Dict, Generator, List, Optional
from void_ai.config.settings import AppSettings, get_settings
from void_ai.diagnostics.logging_config import get_logger
from void_ai.providers.base import (
    AIChunkResponse,
    AIRequest,
    AIResponse,
    BaseAIProvider,
    ProviderError,
    ProviderHealth,
)
from void_ai.providers.gemini import GeminiProvider
from void_ai.providers.openai import OpenAIProvider
from void_ai.providers.openai_compatible import OpenAICompatibleProvider
from void_ai.security.permissions import Permission, permissions

logger = get_logger("providers.manager")


class ProviderManager:
    """Registry and dispatcher for configured AI providers with seamless fallback."""

    def __init__(self, settings: Optional[AppSettings] = None) -> None:
        self.settings = settings or get_settings()
        self._providers: dict[str, BaseAIProvider] = {}
        self._initialize_from_settings()

    def _initialize_from_settings(self) -> None:
        """Instantiate providers based on settings."""
        # Gemini
        gemini_cfg = self.settings.providers.get("gemini")
        gemini_model = gemini_cfg.model if gemini_cfg else "gemini-1.5-flash"
        gemini_timeout = gemini_cfg.timeout_seconds if gemini_cfg else 60
        self.register_provider(
            GeminiProvider(default_model=gemini_model, timeout=gemini_timeout)
        )

        # OpenAI
        openai_cfg = self.settings.providers.get("openai")
        openai_model = openai_cfg.model if openai_cfg else "gpt-4o-mini"
        openai_timeout = openai_cfg.timeout_seconds if openai_cfg else 60
        self.register_provider(
            OpenAIProvider(default_model=openai_model, timeout=openai_timeout)
        )

        # OpenAI Compatible
        compat_cfg = self.settings.providers.get("openai_compatible")
        endpoint = compat_cfg.endpoint if compat_cfg and compat_cfg.endpoint else "http://localhost:11434/v1"
        compat_model = compat_cfg.model if compat_cfg else "llama3"
        compat_timeout = compat_cfg.timeout_seconds if compat_cfg else 60
        self.register_provider(
            OpenAICompatibleProvider(
                endpoint=endpoint, default_model=compat_model, timeout=compat_timeout
            )
        )

    def register_provider(self, provider: BaseAIProvider) -> None:
        """Register an AI provider instance."""
        self._providers[provider.name] = provider
        logger.debug(f"Registered AI provider: {provider.name}")

    def get_provider(self, name: str) -> Optional[BaseAIProvider]:
        return self._providers.get(name.lower())

    def get_active_provider(self) -> BaseAIProvider:
        """Retrieve the currently designated active AI provider."""
        active_name = self.settings.active_provider.lower()
        provider = self.get_provider(active_name)
        if not provider:
            # Fallback to first available provider
            available = list(self._providers.values())
            if not available:
                raise RuntimeError("No AI providers are registered in VOID AI.")
            return available[0]
        return provider

    def set_active_provider(self, name: str, model: Optional[str] = None) -> None:
        """Change the active AI provider."""
        name_lower = name.lower()
        if name_lower not in self._providers:
            raise ValueError(f"Provider '{name}' is not registered.")
        self.settings.active_provider = name_lower
        if model:
            self.settings.active_model = model

    def list_available_providers(self) -> list[str]:
        return list(self._providers.keys())

    def check_active_provider_health(self) -> ProviderHealth:
        provider = self.get_active_provider()
        return provider.check_connection()

    def check_all_providers(self) -> dict[str, ProviderHealth]:
        return {name: prov.check_connection() for name, prov in self._providers.items()}

    def execute_with_fallback(
        self,
        request: AIRequest,
        stream: bool = False,
    ) -> AIResponse:
        """Execute request on active provider with fallback to alternative if configured."""
        permissions.require(Permission.INVOKE_AI_PROVIDER)
        primary = self.get_active_provider()
        target_model = request.model or self.settings.active_model

        active_cfg = self.settings.providers.get(primary.name)
        fallback_name = active_cfg.fallback_provider if active_cfg else None

        try:
            logger.info(f"Submitting AI request to primary provider: {primary.name} ({target_model})")
            return primary.generate_response(request)
        except ProviderError as primary_err:
            logger.warning(
                f"Primary provider '{primary.name}' failed: {primary_err}."
            )
            if fallback_name and fallback_name.lower() in self._providers:
                fallback_prov = self._providers[fallback_name.lower()]
                logger.info(
                    f"Attempting fallback to configured alternative provider: {fallback_prov.name}"
                )
                try:
                    fallback_req = AIRequest(
                        messages=request.messages,
                        model=self.settings.providers.get(fallback_prov.name, active_cfg).model,
                        max_tokens=request.max_tokens,
                        temperature=request.temperature,
                        system_instruction=request.system_instruction,
                        metadata={**request.metadata, "fallback_from": primary.name},
                    )
                    resp = fallback_prov.generate_response(fallback_req)
                    resp.metadata["used_fallback"] = True
                    resp.metadata["primary_error"] = str(primary_err)
                    return resp
                except Exception as fb_err:
                    logger.error(f"Fallback provider '{fallback_prov.name}' also failed: {fb_err}")
                    raise primary_err
            raise

    def stream_with_fallback(
        self, request: AIRequest
    ) -> Generator[AIChunkResponse, None, None]:
        """Stream response chunks from active provider."""
        permissions.require(Permission.INVOKE_AI_PROVIDER)
        primary = self.get_active_provider()
        logger.info(f"Initiating AI streaming with provider: {primary.name}")
        yield from primary.stream_response(request)


_GLOBAL_PROVIDER_MANAGER: Optional[ProviderManager] = None


def get_provider_manager() -> ProviderManager:
    global _GLOBAL_PROVIDER_MANAGER
    if _GLOBAL_PROVIDER_MANAGER is None:
        _GLOBAL_PROVIDER_MANAGER = ProviderManager()
    return _GLOBAL_PROVIDER_MANAGER
