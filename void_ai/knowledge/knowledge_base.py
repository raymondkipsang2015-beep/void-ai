"""Implementation of General Knowledge Service (Memory System B).

Maintains reusable, domain-specific technical concepts, references, and solutions.
Strictly separated from Personal Memory.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional
from uuid import uuid4

from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.database.models import GeneralKnowledgeRecord
from void_ai.database.repositories import GeneralKnowledgeRepository
from void_ai.diagnostics.logging_config import get_logger
from void_ai.knowledge.interfaces import IKnowledgeBaseService
from void_ai.security.permissions import Permission, permissions

logger = get_logger("knowledge.base")


class KnowledgeBaseService(IKnowledgeBaseService):
    """General Knowledge Service managing reusable domain and technical intelligence."""

    def __init__(self, db: Optional[DatabaseConnection] = None, km: Optional[Any] = None) -> None:
        self.db = db or get_connection()
        self.repo = GeneralKnowledgeRepository(self.db)
        from void_ai.knowledge.knowledge_manager import get_knowledge_manager
        self.km = km or get_knowledge_manager()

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
        permissions.require(Permission.WRITE_GENERAL_KNOWLEDGE)
        # Add to the new dedicated General Knowledge Engine
        try:
            self.km.add_knowledge(
                title=title,
                content=content,
                subject=topic,
                category=category,
                source=source,
                keywords=tags,
                verified=verified,
                metadata=metadata,
            )
        except Exception as e:
            logger.debug(f"KnowledgeManager ingestion notice: {e}")

        # Also preserve record in repository for backward compatibility
        now = datetime.utcnow().isoformat()
        record_id = f"gk_{uuid4().hex[:16]}"
        record = GeneralKnowledgeRecord(
            id=record_id,
            category=category.strip().lower(),
            topic=topic.strip(),
            title=title.strip(),
            content=content.strip(),
            verified=verified,
            created_at=now,
            updated_at=now,
            source=source.strip(),
            tags=tags or [],
            metadata=metadata or {},
        )
        self.repo.save(record)
        logger.info(
            f"Added general knowledge entry '{record.title}' [category={record.category}] (ID: {record.id})"
        )
        return record

    def get_by_category(
        self, category: str, limit: int = 50
    ) -> list[GeneralKnowledgeRecord]:
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)
        return self.repo.list_by_category(category=category.strip().lower(), limit=limit)

    def search_knowledge(
        self, query: str, limit: int = 20
    ) -> list[GeneralKnowledgeRecord]:
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)
        return self.repo.search(query=query.strip(), limit=limit)

    def verify_entry(self, record_id: str, verified: bool = True) -> bool:
        permissions.require(Permission.VERIFY_GENERAL_KNOWLEDGE)
        now = datetime.utcnow().isoformat()
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                UPDATE general_knowledge
                SET verified = ?, updated_at = ?
                WHERE id = ?;
                """,
                (1 if verified else 0, now, record_id),
            )
            success = cursor.rowcount > 0
            if success:
                logger.info(f"Updated verification state for general knowledge record {record_id} to {verified}")
            return success
