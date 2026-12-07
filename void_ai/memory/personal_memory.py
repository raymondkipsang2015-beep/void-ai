"""Implementation of Personal Memory Service (Memory System A).

Maintains strictly isolated, user-specific memories (preferences, facts, instructions).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional
from uuid import uuid4

from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.database.models import PersonalMemoryRecord
from void_ai.database.repositories import PersonalMemoryRepository
from void_ai.diagnostics.logging_config import get_logger
from void_ai.memory.interfaces import IPersonalMemoryService
from void_ai.memory.memory_models import (
    MemoryCategory,
    MemoryImportance,
    PersonalMemoryItem,
)
from void_ai.memory.memory_repository import MemoryRepository
from void_ai.security.permissions import Permission, permissions

logger = get_logger("memory.personal")


class PersonalMemoryService(IPersonalMemoryService):
    """Personal memory service managing isolated user-specific data."""

    def __init__(self, db: Optional[DatabaseConnection] = None) -> None:
        self.db = db or get_connection()
        self.repo = PersonalMemoryRepository(self.db)
        self.rich_repo = MemoryRepository(self.db)

    def store_fact(
        self,
        user_id: str,
        key: str,
        content: str,
        memory_type: str = "fact",
        confidence: float = 1.0,
        metadata: Optional[dict[str, Any]] = None,
    ) -> PersonalMemoryRecord:
        permissions.require(Permission.WRITE_PERSONAL_MEMORY)
        now = datetime.utcnow().isoformat()
        record_id = f"pm_{uuid4().hex[:16]}"
        record = PersonalMemoryRecord(
            id=record_id,
            user_id=user_id.strip(),
            memory_type=memory_type.strip(),
            key=key.strip(),
            content=content.strip(),
            confidence=confidence,
            created_at=now,
            updated_at=now,
            source="user_approved",
            metadata=metadata or {},
        )
        self.repo.save(record)

        # Also store in rich memory records for unified search and management
        cat = MemoryCategory.USER_PREFERENCES if memory_type == "preference" else MemoryCategory.USER_PROFILE_CONTEXT
        rich_item = PersonalMemoryItem(
            id=record_id,
            user_id=user_id.strip(),
            category=cat,
            title=key.strip(),
            content=content.strip(),
            importance=MemoryImportance.HIGH if memory_type == "preference" else MemoryImportance.NORMAL,
            confidence=confidence,
            created_at=now,
            updated_at=now,
            metadata=metadata or {},
        )
        self.rich_repo.save(rich_item)

        logger.info(f"Stored personal memory '{record.key}' for user '{user_id}' (ID: {record.id})")
        return record

    def get_user_memories(
        self, user_id: str, memory_type: Optional[str] = None, limit: int = 50
    ) -> list[PersonalMemoryRecord]:
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        memories = self.repo.list_by_user(user_id=user_id.strip(), limit=limit)
        if memory_type:
            memories = [m for m in memories if m.memory_type == memory_type]
        return memories

    def delete_memory(self, user_id: str, memory_id: str) -> bool:
        permissions.require(Permission.DELETE_PERSONAL_MEMORY)
        memories = self.repo.list_by_user(user_id=user_id.strip(), limit=1000)
        target = next((m for m in memories if m.id == memory_id), None)
        if not target:
            # Check rich repo as well
            rich_item = self.rich_repo.get(memory_id, user_id)
            if rich_item:
                return self.rich_repo.delete_record(memory_id, user_id, soft=False)
            return False
        self.rich_repo.delete_record(memory_id, user_id, soft=False)
        return self.repo.delete(memory_id)

    def clear_user_memories(self, user_id: str) -> int:
        permissions.require(Permission.DELETE_PERSONAL_MEMORY)
        with self.db.transaction() as cursor:
            cursor.execute("DELETE FROM personal_memory_records WHERE user_id = ?;", (user_id.strip(),))
            cursor.execute("DELETE FROM personal_memory WHERE user_id = ?;", (user_id.strip(),))
            return cursor.rowcount
