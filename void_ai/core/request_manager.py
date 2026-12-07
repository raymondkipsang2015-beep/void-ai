"""Request execution lifecycle, cancellation tokens, and retry logic."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional, TypeVar
from void_ai.diagnostics.logging_config import get_logger
from void_ai.providers.base import (
    AIRequest,
    AIResponse,
    ProviderError,
    RateLimitError,
    TimeoutError,
)

logger = get_logger("core.request_manager")

T = TypeVar("T")


class CancellationToken:
    """Thread-safe cancellation signal for running AI requests."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()


class RequestManager:
    """Coordinates execution, timeouts, and automatic retries for transient failures."""

    def __init__(self, max_retries: int = 2, backoff_factor: float = 1.0) -> None:
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor

    def execute_with_retry(
        self,
        func: Callable[[], T],
        cancellation_token: Optional[CancellationToken] = None,
    ) -> T:
        """Execute a callable with bounded exponential backoff on recoverable errors."""
        attempt = 0
        while True:
            if cancellation_token and cancellation_token.is_cancelled:
                raise InterruptedError("Request was cancelled by the user.")

            try:
                return func()
            except (RateLimitError, TimeoutError) as e:
                attempt += 1
                if attempt > self.max_retries:
                    logger.error(f"Request failed after {attempt} attempts: {e}")
                    raise

                sleep_time = self.backoff_factor * (2 ** (attempt - 1))
                logger.warning(
                    f"Recoverable error ({type(e).__name__}); retrying in {sleep_time:.1f}s (attempt {attempt}/{self.max_retries})..."
                )
                time.sleep(sleep_time)
            except Exception as e:
                # Non-recoverable error (e.g. AuthenticationError), fail immediately
                logger.error(f"Non-recoverable request failure: {e}")
                raise
