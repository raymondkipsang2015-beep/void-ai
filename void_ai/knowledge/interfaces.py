"""Interface for the VOID General Knowledge repository (Memory System B)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, List, Optional
from void_ai.database.models import GeneralKnowledgeRecord


class IKnowledgeBaseService(ABC):
    """Abstract interface for reusable general knowledge operations."""

    @abstractmethod
    def add_knowledge(
        self,
        category: str,
        topic: str,
        title: str,
        content: str,
        tags: Optional[list[str]] = None,
        verified: bool = False,
        source: str = "curated",
        metadata: Optional[dict[str, Any]] = None,
    ) -> GeneralKnowledgeRecord:
        """Add a general knowledge entry."""
        pass

    @abstractmethod
    def get_by_category(
        self, category: str, limit: int = 50
    ) -> list[GeneralKnowledgeRecord]:
        """Retrieve knowledge items in a domain category."""
        pass

    @abstractmethod
    def search_knowledge(
        self, query: str, limit: int = 20
    ) -> list[GeneralKnowledgeRecord]:
        """Search knowledge entries across title, content, and topic."""
        pass

    @abstractmethod
    def verify_entry(self, record_id: str, verified: bool = True) -> bool:
        """Mark a knowledge record as verified."""
        pass
