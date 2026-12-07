"""Interface for the isolated VOID Personal Memory subsystem (Memory System A)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, List, Optional
from void_ai.database.models import PersonalMemoryRecord


class IPersonalMemoryService(ABC):
    """Abstract interface for user-specific personal memory operations."""

    @abstractmethod
    def store_fact(
        self,
        user_id: str,
        key: str,
        content: str,
        memory_type: str = "fact",
        confidence: float = 1.0,
        metadata: Optional[dict[str, Any]] = None,
    ) -> PersonalMemoryRecord:
        """Store or update a personal user fact or preference."""
        pass

    @abstractmethod
    def get_user_memories(
        self, user_id: str, memory_type: Optional[str] = None, limit: int = 50
    ) -> list[PersonalMemoryRecord]:
        """Retrieve memories isolated strictly to the specified user."""
        pass

    @abstractmethod
    def delete_memory(self, user_id: str, memory_id: str) -> bool:
        """Delete an individual user memory."""
        pass

    @abstractmethod
    def clear_user_memories(self, user_id: str) -> int:
        """Clear all personal memories for a user."""
        pass
