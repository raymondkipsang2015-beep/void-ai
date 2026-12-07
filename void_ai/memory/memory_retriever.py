"""Intelligent retrieval service for user-isolated personal memory."""

from __future__ import annotations

from typing import List, Optional
from void_ai.diagnostics.logging_config import get_logger
from void_ai.memory.memory_models import MemoryStatus, PersonalMemoryItem
from void_ai.memory.memory_ranker import MemoryRanker
from void_ai.memory.memory_repository import MemoryRepository

logger = get_logger("memory.retriever")


class MemoryRetriever:
    """Retrieves and contextualizes relevant personal memories for prompt augmentation."""

    def __init__(self, repo: MemoryRepository) -> None:
        self.repo = repo

    def retrieve_relevant(
        self,
        user_id: str,
        query: str,
        limit: int = 5,
        min_threshold: float = 0.20,
    ) -> list[PersonalMemoryItem]:
        """Fetch active user memories and return the top scored relevant records."""
        # 1. Fetch active memories for the specified user
        candidates = self.repo.list_records(
            user_id=user_id,
            status=MemoryStatus.ACTIVE,
            limit=250,
        )
        if not candidates:
            return []

        # 2. Score and rank against the user query
        ranked_results = MemoryRanker.rank_memories(
            query=query,
            memories=candidates,
            min_threshold=min_threshold,
            limit=limit,
        )

        matched_items = [r.item for r in ranked_results]

        # 3. Update last_accessed timestamp for retrieved records
        if matched_items:
            self.repo.touch_accessed([item.id for item in matched_items])
            logger.info(
                f"Retrieved {len(matched_items)} relevant personal memories for user '{user_id}'"
            )

        return matched_items

    @classmethod
    def format_context_block(cls, memories: list[PersonalMemoryItem]) -> str:
        """Format retrieved memories into a clean context block for the AI model."""
        if not memories:
            return ""

        lines = [
            "### [VOID PERSONAL MEMORY CONTEXT]",
            "The following verified information about the user was retrieved from independent local memory:",
        ]
        for m in memories:
            category_tag = m.category.value.replace("_", " ").upper()
            lines.append(f"- [{category_tag} / {m.importance.value.upper()}] {m.title}: {m.content}")

        lines.append(
            "Adhere to these preferences and instructions when addressing the user request."
        )
        lines.append("### [END MEMORY CONTEXT]\n")
        return "\n".join(lines)
