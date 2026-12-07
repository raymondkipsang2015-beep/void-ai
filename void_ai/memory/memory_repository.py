"""SQLite repository for personal memory records, version history, and metrics."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, List, Optional
from uuid import uuid4

from void_ai.database.connection import DatabaseConnection
from void_ai.diagnostics.logging_config import get_logger
from void_ai.memory.memory_models import (
    MemoryCategory,
    MemoryHistoryItem,
    MemoryImportance,
    MemoryStats,
    MemoryStatus,
    PersonalMemoryItem,
    PrivacyLevel,
)
from void_ai.security.permissions import Permission, permissions

logger = get_logger("memory.repository")


class MemoryRepository:
    """Manages CRUD, history audits, and search queries for personal memory tables."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def save(self, item: PersonalMemoryItem) -> PersonalMemoryItem:
        """Insert or replace a personal memory record."""
        permissions.require(Permission.WRITE_PERSONAL_MEMORY)
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO personal_memory_records (
                    id, user_id, category, title, content, importance, confidence,
                    privacy_level, status, source, source_id, created_at, updated_at,
                    last_accessed, expires_at, version, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    content = excluded.content,
                    category = excluded.category,
                    importance = excluded.importance,
                    confidence = excluded.confidence,
                    privacy_level = excluded.privacy_level,
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    last_accessed = excluded.last_accessed,
                    expires_at = excluded.expires_at,
                    version = excluded.version,
                    metadata = excluded.metadata;
                """,
                (
                    item.id,
                    item.user_id,
                    item.category.value,
                    item.title,
                    item.content,
                    item.importance.value,
                    item.confidence,
                    item.privacy_level.value,
                    item.status.value,
                    item.source,
                    item.source_id,
                    item.created_at,
                    item.updated_at,
                    item.last_accessed,
                    item.expires_at,
                    item.version,
                    item.metadata_json,
                ),
            )
        return item

    def get(self, memory_id: str, user_id: str) -> Optional[PersonalMemoryItem]:
        """Retrieve a specific memory by ID strictly scoped to user_id."""
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, user_id, category, title, content, importance, confidence,
                   privacy_level, status, source, source_id, created_at, updated_at,
                   last_accessed, expires_at, version, metadata
            FROM personal_memory_records
            WHERE id = ? AND user_id = ?;
            """,
            (memory_id, user_id),
        )
        row = cursor.fetchone()
        if not row:
            return None
        return self._row_to_item(row)

    def list_records(
        self,
        user_id: str,
        category: Optional[MemoryCategory] = None,
        status: Optional[MemoryStatus] = None,
        importance: Optional[MemoryImportance] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[PersonalMemoryItem]:
        """List personal memories with category, status, and importance filters."""
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()

        query = [
            """
            SELECT id, user_id, category, title, content, importance, confidence,
                   privacy_level, status, source, source_id, created_at, updated_at,
                   last_accessed, expires_at, version, metadata
            FROM personal_memory_records
            WHERE user_id = ?
            """
        ]
        params: list[Any] = [user_id]

        if category:
            query.append("AND category = ?")
            params.append(category.value if hasattr(category, "value") else str(category))
        if status:
            query.append("AND status = ?")
            params.append(status.value if hasattr(status, "value") else str(status))
        if importance:
            query.append("AND importance = ?")
            params.append(importance.value if hasattr(importance, "value") else str(importance))

        query.append("ORDER BY updated_at DESC LIMIT ? OFFSET ?;")
        params.extend([limit, offset])

        cursor.execute(" ".join(query), tuple(params))
        return [self._row_to_item(r) for r in cursor.fetchall()]

    def search_records(
        self,
        user_id: str,
        search_term: str,
        status: MemoryStatus = MemoryStatus.ACTIVE,
        limit: int = 50,
    ) -> list[PersonalMemoryItem]:
        """Perform user-isolated keyword search across memory title and content."""
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        wildcard = f"%{search_term.strip()}%"
        cursor.execute(
            """
            SELECT id, user_id, category, title, content, importance, confidence,
                   privacy_level, status, source, source_id, created_at, updated_at,
                   last_accessed, expires_at, version, metadata
            FROM personal_memory_records
            WHERE user_id = ? AND status = ?
              AND (title LIKE ? OR content LIKE ? OR category LIKE ?)
            ORDER BY updated_at DESC
            LIMIT ?;
            """,
            (user_id, status.value, wildcard, wildcard, wildcard, limit),
        )
        return [self._row_to_item(r) for r in cursor.fetchall()]

    def update_record(
        self,
        item: PersonalMemoryItem,
        change_reason: str,
        modified_by: str = "system",
    ) -> PersonalMemoryItem:
        """Update an existing record, bump version, and archive current state into history."""
        permissions.require(Permission.WRITE_PERSONAL_MEMORY)
        # Fetch current record to archive
        existing = self.get(item.id, item.user_id)
        if existing:
            history_id = f"pmh_{uuid4().hex[:12]}"
            with self.db.transaction() as cursor:
                cursor.execute(
                    """
                    INSERT INTO personal_memory_history (
                        id, memory_id, version, title, content, category, importance, change_reason, updated_at, modified_by
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        history_id,
                        existing.id,
                        existing.version,
                        existing.title,
                        existing.content,
                        existing.category.value,
                        existing.importance.value,
                        change_reason,
                        datetime.utcnow().isoformat(),
                        modified_by,
                    ),
                )
            item.version = existing.version + 1

        item.updated_at = datetime.utcnow().isoformat()
        return self.save(item)

    def delete_record(self, memory_id: str, user_id: str, soft: bool = True) -> bool:
        """Delete or archive a memory record."""
        permissions.require(Permission.DELETE_PERSONAL_MEMORY)
        if soft:
            with self.db.transaction() as cursor:
                cursor.execute(
                    """
                    UPDATE personal_memory_records
                    SET status = 'deleted', updated_at = ?
                    WHERE id = ? AND user_id = ?;
                    """,
                    (datetime.utcnow().isoformat(), memory_id, user_id),
                )
                return cursor.rowcount > 0
        else:
            with self.db.transaction() as cursor:
                cursor.execute("DELETE FROM personal_memory_history WHERE memory_id = ?;", (memory_id,))
                cursor.execute(
                    "DELETE FROM personal_memory_records WHERE id = ? AND user_id = ?;",
                    (memory_id, user_id),
                )
                return cursor.rowcount > 0

    def archive_record(self, memory_id: str, user_id: str) -> bool:
        """Mark memory as archived."""
        permissions.require(Permission.WRITE_PERSONAL_MEMORY)
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                UPDATE personal_memory_records
                SET status = 'archived', updated_at = ?
                WHERE id = ? AND user_id = ?;
                """,
                (datetime.utcnow().isoformat(), memory_id, user_id),
            )
            return cursor.rowcount > 0

    def restore_record(self, memory_id: str, user_id: str) -> bool:
        """Restore an archived or soft-deleted record back to active."""
        permissions.require(Permission.WRITE_PERSONAL_MEMORY)
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                UPDATE personal_memory_records
                SET status = 'active', updated_at = ?
                WHERE id = ? AND user_id = ?;
                """,
                (datetime.utcnow().isoformat(), memory_id, user_id),
            )
            return cursor.rowcount > 0

    def list_history(self, memory_id: str) -> list[MemoryHistoryItem]:
        """Fetch all historical audit snapshots for a memory record."""
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, memory_id, version, title, content, category, importance, change_reason, updated_at, modified_by
            FROM personal_memory_history
            WHERE memory_id = ?
            ORDER BY version DESC;
            """,
            (memory_id,),
        )
        return [
            MemoryHistoryItem(
                id=r["id"],
                memory_id=r["memory_id"],
                version=r["version"],
                title=r["title"],
                content=r["content"],
                category=MemoryCategory(r["category"]),
                importance=MemoryImportance(r["importance"]),
                change_reason=r["change_reason"],
                updated_at=r["updated_at"],
                modified_by=r["modified_by"],
            )
            for r in cursor.fetchall()
        ]

    def touch_accessed(self, memory_ids: list[str]) -> None:
        """Update last_accessed timestamp for retrieved memories."""
        if not memory_ids:
            return
        now = datetime.utcnow().isoformat()
        with self.db.transaction() as cursor:
            placeholders = ",".join("?" for _ in memory_ids)
            cursor.execute(
                f"UPDATE personal_memory_records SET last_accessed = ? WHERE id IN ({placeholders});",
                (now, *memory_ids),
            )

    def delete_expired_records(self, user_id: str) -> int:
        """Clean up records that have passed their expires_at timestamp."""
        now = datetime.utcnow().isoformat()
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                UPDATE personal_memory_records
                SET status = 'deleted', updated_at = ?
                WHERE user_id = ? AND expires_at IS NOT NULL AND expires_at < ? AND status != 'deleted';
                """,
                (now, user_id, now),
            )
            return cursor.rowcount

    def get_stats(self, user_id: str) -> MemoryStats:
        """Gather dashboard statistics for personal memory."""
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT
                COUNT(*),
                SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'archived' THEN 1 ELSE 0 END),
                SUM(CASE WHEN category = 'temporary_context' THEN 1 ELSE 0 END),
                SUM(CASE WHEN status = 'pending_approval' THEN 1 ELSE 0 END),
                SUM(CASE WHEN importance IN ('critical', 'high') AND status = 'active' THEN 1 ELSE 0 END)
            FROM personal_memory_records
            WHERE user_id = ?;
            """,
            (user_id,),
        )
        row = cursor.fetchone()

        # Count by category
        cursor.execute(
            """
            SELECT category, COUNT(*)
            FROM personal_memory_records
            WHERE user_id = ? AND status = 'active'
            GROUP BY category;
            """,
            (user_id,),
        )
        cat_counts = {r[0]: r[1] for r in cursor.fetchall()}

        db_path = self.db.db_path
        db_size_kb = db_path.stat().st_size / 1024 if db_path.exists() else 0.0

        return MemoryStats(
            total_memories=row[0] or 0,
            active_memories=row[1] or 0,
            archived_memories=row[2] or 0,
            temporary_memories=row[3] or 0,
            pending_approvals=row[4] or 0,
            critical_or_high_memories=row[5] or 0,
            by_category=cat_counts,
            database_size_kb=round(db_size_kb, 1),
        )

    def _row_to_item(self, r: Any) -> PersonalMemoryItem:
        meta = r["metadata"]
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:
                meta = {}
        return PersonalMemoryItem(
            id=r["id"],
            user_id=r["user_id"],
            category=MemoryCategory(r["category"]),
            title=r["title"],
            content=r["content"],
            importance=MemoryImportance(r["importance"]),
            confidence=float(r["confidence"]),
            privacy_level=PrivacyLevel(r["privacy_level"]),
            status=MemoryStatus(r["status"]),
            source=r["source"],
            source_id=r["source_id"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            last_accessed=r["last_accessed"],
            expires_at=r["expires_at"],
            version=r["version"],
            metadata=meta,
        )
