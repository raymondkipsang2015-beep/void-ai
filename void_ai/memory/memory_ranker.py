"""Multi-factor relevance ranking algorithm for memory retrieval."""

from __future__ import annotations

import math
import re
from datetime import datetime
from typing import List, Set
from void_ai.memory.memory_models import MemoryRetrievalResult, PersonalMemoryItem


class MemoryRanker:
    """Ranks retrieved memories based on lexical similarity, category relevance, importance, and recency."""

    STOPWORDS = {
        "the", "a", "an", "is", "are", "was", "were", "and", "or", "in", "on", "at",
        "to", "for", "with", "by", "from", "about", "what", "which", "who", "whom",
        "this", "that", "these", "those", "can", "could", "would", "should", "my", "me",
        "i", "you", "your", "it", "its", "do", "does", "did", "how", "why", "help"
    }

    @classmethod
    def score_item(
        cls, query: str, item: PersonalMemoryItem
    ) -> MemoryRetrievalResult:
        """Calculate combined relevance score (0.0 to 1.0) for a memory item against a query."""
        query_tokens = cls._tokenize(query)
        if not query_tokens:
            return MemoryRetrievalResult(item=item, score=0.0)

        title_tokens = cls._tokenize(item.title)
        content_tokens = cls._tokenize(item.content)
        category_tokens = cls._tokenize(item.category.value)

        match_reasons: list[str] = []

        # 1. Lexical Content Matching (Jaccard + Overlap)
        all_item_tokens = title_tokens | content_tokens | category_tokens
        intersect = query_tokens.intersection(all_item_tokens)
        if not intersect:
            # Check for exact substring match
            if query.lower() in item.content.lower() or query.lower() in item.title.lower():
                intersect = query_tokens
                match_reasons.append("Exact phrase match")
            else:
                return MemoryRetrievalResult(item=item, score=0.0)

        lexical_score = len(intersect) / len(query_tokens)
        match_reasons.append(f"Keyword match ({len(intersect)} terms: {', '.join(intersect)})")

        # 2. Title Weight Bonus
        title_intersect = query_tokens.intersection(title_tokens)
        title_bonus = 0.25 if title_intersect else 0.0

        # 3. Importance Weight (Critical: 1.0, High: 0.8, Normal: 0.5)
        importance_multiplier = item.importance.score

        # 4. Confidence Factor
        confidence_multiplier = max(0.5, item.confidence)

        # 5. Recency / Decay Factor
        recency_factor = cls._calculate_recency(item.updated_at)

        # Final Combined Score
        base_score = (lexical_score * 0.55) + (title_bonus * 0.15) + (importance_multiplier * 0.20) + (recency_factor * 0.10)
        final_score = min(1.0, base_score * confidence_multiplier)

        return MemoryRetrievalResult(
            item=item, score=round(final_score, 4), match_reasons=match_reasons
        )

    @classmethod
    def rank_memories(
        cls,
        query: str,
        memories: list[PersonalMemoryItem],
        min_threshold: float = 0.20,
        limit: int = 5,
    ) -> list[MemoryRetrievalResult]:
        """Score, filter by threshold, and sort memories in descending relevance."""
        results: list[MemoryRetrievalResult] = []
        for mem in memories:
            if mem.is_expired:
                continue
            res = cls.score_item(query, mem)
            if res.score >= min_threshold:
                results.append(res)

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:limit]

    @classmethod
    def _tokenize(cls, text: str) -> set[str]:
        words = re.findall(r"\b[a-zA-Z0-9_]{2,}\b", text.lower())
        return {w for w in words if w not in cls.STOPWORDS}

    @classmethod
    def _calculate_recency(cls, timestamp_str: str) -> float:
        """Calculate freshness score from 1.0 (today) down to 0.4 (older than 60 days)."""
        try:
            dt = datetime.fromisoformat(timestamp_str)
            days = (datetime.utcnow() - dt).days
            if days <= 1:
                return 1.0
            elif days <= 7:
                return 0.9
            elif days <= 30:
                return 0.7
            elif days <= 90:
                return 0.5
            return 0.4
        except Exception:
            return 0.5
