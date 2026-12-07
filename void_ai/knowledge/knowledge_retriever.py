"""Intelligent retrieval and ranking engine for VOID General Knowledge.

Combines SQLite FTS5 BM25 search, keyword matching, verification confidence,
importance weighting, and conceptual relation expansion.
Formats context blocks for the AI response pipeline.
"""

from __future__ import annotations

import re
from typing import List, Optional, Set
from void_ai.diagnostics.logging_config import get_logger
from void_ai.knowledge.knowledge_database import KnowledgeDatabase
from void_ai.knowledge.knowledge_models import (
    KnowledgeRecord,
    KnowledgeSearchResult,
    VerificationStatus,
)
from void_ai.security.permissions import Permission, permissions

logger = get_logger("knowledge.retriever")


class KnowledgeRetriever:
    """Retrieves and ranks general knowledge for search queries and AI context injection."""

    def __init__(self, db: KnowledgeDatabase) -> None:
        self.db = db

    def search(
        self,
        query: str,
        category: Optional[str] = None,
        subject: Optional[str] = None,
        verification_status: Optional[str] = None,
        source: Optional[str] = None,
        limit: int = 5,
        include_related: bool = True,
    ) -> list[KnowledgeSearchResult]:
        """Search and rank relevant knowledge entries."""
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)

        clean_query = query.strip()
        if not clean_query:
            return []

        # 1. Retrieve candidates via FTS5 and keyword search
        fts_matches = self.db.search_fts(
            query=clean_query,
            category=category,
            verification_status=verification_status,
            limit=limit * 2,
        )

        keyword_matches = self.db.search_keyword(
            query=clean_query,
            category=category,
            verification_status=verification_status,
            limit=limit * 2,
        )

        # Merge unique records
        record_map: dict[str, KnowledgeRecord] = {}
        fts_scores: dict[str, float] = {}

        for rec, score in fts_matches:
            record_map[rec.id] = rec
            fts_scores[rec.id] = score

        for rec in keyword_matches:
            if rec.id not in record_map:
                record_map[rec.id] = rec
                fts_scores[rec.id] = 0.5

        # 2. Score and rank candidates
        query_tokens = set(re.findall(r"\b[a-z]{3,}\b", clean_query.lower()))
        scored_results: list[KnowledgeSearchResult] = []

        status_multipliers = {
            VerificationStatus.VERIFIED: 1.25,
            VerificationStatus.UNVERIFIED: 1.0,
            VerificationStatus.PENDING: 0.9,
            VerificationStatus.DISPUTED: 0.75,
            VerificationStatus.OUTDATED: 0.4,
            VerificationStatus.REJECTED: 0.0,
        }

        for rec_id, rec in record_map.items():
            # Exclude rejected records unless explicitly filtered
            if rec.verification_status == VerificationStatus.REJECTED and verification_status != "rejected":
                continue

            # Subject or source filter if specified
            if subject and subject.lower() not in rec.subject.lower():
                continue
            if source and source.lower() not in rec.source.lower():
                continue

            title_tokens = set(re.findall(r"\b[a-z]{3,}\b", rec.title.lower()))
            content_tokens = set(re.findall(r"\b[a-z]{3,}\b", rec.content.lower()))
            subject_tokens = set(re.findall(r"\b[a-z]{3,}\b", rec.subject.lower()))

            matched_title = query_tokens & title_tokens
            matched_content = query_tokens & content_tokens
            matched_subject = query_tokens & subject_tokens
            all_matched = matched_title | matched_content | matched_subject

            # Calculate component scores (normalized between 0.0 and 1.0)
            title_score = len(matched_title) / max(1, len(query_tokens))
            content_score = len(matched_content) / max(1, len(query_tokens))
            subject_score = len(matched_subject) / max(1, len(query_tokens))
            fts_norm = min(1.0, fts_scores.get(rec_id, 0.5) / 5.0)

            lexical_score = (0.4 * title_score) + (0.35 * content_score) + (0.25 * subject_score)
            importance_norm = rec.importance / 5.0
            confidence_norm = max(0.1, min(1.0, rec.confidence))
            stat_mult = status_multipliers.get(rec.verification_status, 1.0)

            # Combined score: 0.40 Lexical + 0.20 FTS + 0.20 Confidence + 0.20 Importance * Status Multiplier
            final_score = (
                (0.40 * lexical_score)
                + (0.20 * fts_norm)
                + (0.20 * confidence_norm)
                + (0.20 * importance_norm)
            ) * stat_mult

            # Fetch related records if requested
            related_recs: list[KnowledgeRecord] = []
            if include_related:
                related_recs = self.db.get_related_records(rec.id)

            scored_results.append(
                KnowledgeSearchResult(
                    record=rec,
                    relevance_score=final_score,
                    matched_terms=sorted(list(all_matched)),
                    is_fts_match=rec_id in fts_scores and fts_scores[rec_id] > 0.6,
                    related_records=related_recs[:3],
                )
            )

        # Sort descending by relevance score
        scored_results.sort(key=lambda x: x.relevance_score, reverse=True)
        top_results = scored_results[:limit]
        return top_results

    def format_knowledge_context(self, results: list[KnowledgeSearchResult]) -> str:
        """Format retrieved general knowledge records into a structured context block for the AI response pipeline."""
        if not results:
            return ""

        lines = [
            "[VOID GENERAL KNOWLEDGE CONTEXT]",
            "The following reusable, factual general knowledge was retrieved from your local offline knowledge base.",
            "Use this factual information when answering questions, and respect the verification status and source citations:",
            "",
        ]

        for i, item in enumerate(results, 1):
            rec = item.record
            status_label = rec.verification_status.value.upper()
            lines.append(
                f"{i}. [{status_label}] Topic: {rec.title} (Category: {rec.category} | Subject: {rec.subject})"
            )
            lines.append(f"   Content: {rec.content.strip()}")
            lines.append(
                f"   Source: {rec.source}"
                + (f" ({rec.source_url})" if rec.source_url else "")
                + f" | Confidence: {rec.confidence:.2f} | Version: {rec.version}"
            )

            # Clarify status cautions
            if rec.verification_status == VerificationStatus.UNVERIFIED:
                lines.append("   [NOTE: This entry is UNVERIFIED. Present it with appropriate epistemic caution.]")
            elif rec.verification_status == VerificationStatus.DISPUTED:
                lines.append("   [WARNING: This topic is DISPUTED. Conflicting viewpoints or claims exist.]")
            elif rec.verification_status == VerificationStatus.OUTDATED:
                lines.append("   [NOTE: This record is marked OUTDATED or historical.]")

            # Mention related concepts if available
            if item.related_records:
                rel_titles = [f"'{r.title}'" for r in item.related_records]
                lines.append(f"   Related Concepts: {', '.join(rel_titles)}")

            lines.append("")

        lines.append(
            "Adhere strictly to factual accuracy. If facts are marked Unverified or Disputed, explicitly mention this to the user."
        )
        return "\n".join(lines).strip()
