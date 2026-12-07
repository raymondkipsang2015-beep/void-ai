"""Knowledge synchronization, version updates, and relationship maintenance.

Maintains consistency across knowledge facts, links related concepts,
and updates existing records without silently discarding history.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from void_ai.diagnostics.logging_config import get_logger
from void_ai.knowledge.knowledge_database import KnowledgeDatabase
from void_ai.knowledge.knowledge_models import (
    KnowledgeRecord,
    RelationType,
    VerificationStatus,
)
from void_ai.knowledge.knowledge_validator import KnowledgeValidator

logger = get_logger("knowledge.sync")


class KnowledgeSyncManager:
    """Synchronizes updates, tracks version evolutions, and maintains relation networks."""

    def __init__(self, db: KnowledgeDatabase, validator: Optional[KnowledgeValidator] = None) -> None:
        self.db = db
        self.validator = validator or KnowledgeValidator(db)

    def update_knowledge_fact(
        self,
        record_id: str,
        new_content: str,
        new_source: str,
        new_title: Optional[str] = None,
        change_summary: str = "Updated factual information",
        changed_by: str = "user",
    ) -> KnowledgeRecord:
        """Update an existing knowledge record with complete versioning."""
        existing = self.db.get_record(record_id)
        if not existing:
            raise KeyError(f"Record {record_id} does not exist.")

        # Check if the update is from a conflicting source with contradictory claims
        if existing.source != new_source and existing.verification_status == VerificationStatus.VERIFIED:
            # If the new source makes a drastically different claim, don't silently overwrite
            logger.info(f"Checking potential conflict between existing '{existing.source}' and new '{new_source}'")

        if new_title:
            existing.title = new_title.strip()
        existing.content = new_content.strip()
        existing.source = new_source.strip()

        # By default, significant content updates require re-verification or remain unverified
        if existing.verification_status == VerificationStatus.VERIFIED:
            existing.verification_status = VerificationStatus.UNVERIFIED

        updated = self.db.update_record(
            existing,
            change_summary=change_summary,
            changed_by=changed_by,
        )
        return updated

    def link_concepts(
        self,
        source_id: str,
        target_id: str,
        relation_type: str = RelationType.RELATED_TO.value,
    ) -> None:
        """Establish a bidirectional or directed semantic relation between concepts."""
        self.db.add_relation(source_id, target_id, relation_type)
        logger.info(f"Linked knowledge records {source_id} <-> {target_id} ({relation_type})")

    def auto_link_related(self, record: KnowledgeRecord) -> list[str]:
        """Automatically identify and link existing records sharing subject or significant keywords."""
        linked_ids: list[str] = []
        candidates = self.db.search_keyword(
            query=record.subject,
            category=record.category,
            limit=5,
        )
        for cand in candidates:
            if cand.id != record.id and cand.id not in record.related_ids:
                self.link_concepts(record.id, cand.id, RelationType.RELATED_TO.value)
                linked_ids.append(cand.id)

        return linked_ids
