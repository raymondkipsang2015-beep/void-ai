"""Deduplication and conflict detection for incoming memory candidates."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from enum import Enum
from typing import List, Optional, Tuple
from void_ai.memory.memory_models import (
    ExtractedMemoryCandidate,
    MemoryCategory,
    PersonalMemoryItem,
)


class DuplicateAction(str, Enum):
    EXACT_DUPLICATE = "exact_duplicate"  # Completely identical -> skip
    ADDITION = "addition"                # Adds details -> update existing
    CORRECTION = "correction"            # Explicit correction -> update & archive history
    DISTINCT = "distinct"                # New unique memory -> create new
    PROJECT_EXCEPTION = "project_exception"  # Contextual exception -> do not overwrite general


class MemoryDeduplicator:
    """Evaluates candidate memories against existing records to prevent duplication."""

    @classmethod
    def evaluate(
        cls,
        candidate: ExtractedMemoryCandidate,
        existing_memories: list[PersonalMemoryItem],
    ) -> tuple[DuplicateAction, Optional[PersonalMemoryItem]]:
        """Determine whether candidate is duplicate, correction, addition, or distinct."""
        cand_norm = cls._normalize_text(candidate.content)

        # 1. Project-specific exception check:
        # If candidate is a project-specific decision, ensure it does NOT overwrite a global preference
        if candidate.project_scope:
            return DuplicateAction.PROJECT_EXCEPTION, None

        for existing in existing_memories:
            exist_norm = cls._normalize_text(existing.content)

            # Exact content match
            if cand_norm == exist_norm:
                return DuplicateAction.EXACT_DUPLICATE, existing

            # Same category comparisons
            if existing.category == candidate.category:
                ratio = SequenceMatcher(None, cand_norm, exist_norm).ratio()
                if ratio > 0.85:
                    return DuplicateAction.EXACT_DUPLICATE, existing

                # Check if candidate is an explicit correction of existing memory
                if candidate.category == MemoryCategory.USER_CORRECTIONS or cls._is_direct_override(
                    cand_norm, exist_norm
                ):
                    return DuplicateAction.CORRECTION, existing

                # Check if it shares core keywords in the same domain
                overlap = cls._keyword_overlap(cand_norm, exist_norm)
                if overlap > 0.65:
                    return DuplicateAction.ADDITION, existing

        return DuplicateAction.DISTINCT, None

    @classmethod
    def _normalize_text(cls, text: str) -> str:
        t = text.lower().strip()
        t = re.sub(r"[^\w\s]", "", t)
        return " ".join(t.split())

    @classmethod
    def _keyword_overlap(cls, text1: str, text2: str) -> float:
        words1 = set(w for w in text1.split() if len(w) > 3)
        words2 = set(w for w in text2.split() if len(w) > 3)
        if not words1 or not words2:
            return 0.0
        intersection = words1.intersection(words2)
        return len(intersection) / min(len(words1), len(words2))

    @classmethod
    def _is_direct_override(cls, new_text: str, old_text: str) -> bool:
        """Check for linguistic markers indicating an intentional change."""
        override_cues = ["instead of", "changed to", "not using", "switched to", "actually", "now use"]
        return any(cue in new_text for cue in override_cues) and (
            cls._keyword_overlap(new_text, old_text) > 0.40
        )
