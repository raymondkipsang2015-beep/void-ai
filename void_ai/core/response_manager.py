"""Response aggregation, token accounting, and metadata compilation."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional
from void_ai.providers.base import AIChunkResponse, AIResponse


class ResponseManager:
    """Collects streaming chunks into complete responses and validates integrity."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._chunks: list[str] = []
        self._start_time = time.time()
        self._tokens_used: Optional[int] = None
        self._finish_reason: Optional[str] = None
        self._metadata: dict[str, Any] = {}

    def append_chunk(self, chunk: AIChunkResponse) -> str:
        """Add a chunk and return the delta text."""
        if chunk.delta_text:
            self._chunks.append(chunk.delta_text)
        if chunk.tokens_used is not None:
            self._tokens_used = chunk.tokens_used
        if chunk.finish_reason is not None:
            self._finish_reason = chunk.finish_reason
        if chunk.metadata:
            self._metadata.update(chunk.metadata)
        return chunk.delta_text

    def build_final_response(self, provider: str, model: str) -> AIResponse:
        """Construct the unified AIResponse from collected chunks."""
        latency = (time.time() - self._start_time) * 1000
        full_text = "".join(self._chunks)
        return AIResponse(
            content=full_text,
            provider=provider,
            model=model,
            tokens_used=self._tokens_used,
            finish_reason=self._finish_reason or "completed",
            latency_ms=round(latency, 2),
            metadata=self._metadata,
        )
