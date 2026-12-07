"""Repository pattern implementations for safe SQLite database access."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, List, Optional
from uuid import uuid4

from void_ai.database.connection import DatabaseConnection
from void_ai.database.models import (
    BackgroundJobRecord,
    ConversationRecord,
    GeneralKnowledgeRecord,
    MessageRecord,
    PersonalMemoryRecord,
    SystemEventRecord,
)
from void_ai.security.permissions import Permission, permissions
from void_ai.security.validation import InputValidator


class ConversationRepository:
    """Data access repository for Conversations."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def create(
        self,
        title: str,
        provider: str,
        model: str,
        conversation_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ConversationRecord:
        cid = conversation_id or str(uuid4())
        clean_title = InputValidator.sanitize_title(title)
        now = datetime.utcnow().isoformat()
        meta = metadata or {}

        record = ConversationRecord(
            id=cid,
            title=clean_title,
            created_at=now,
            updated_at=now,
            provider=provider,
            model=model,
            status="active",
            metadata=meta,
        )

        with self.db.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO conversations (id, title, created_at, updated_at, provider, model, status, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.id,
                    record.title,
                    record.created_at,
                    record.updated_at,
                    record.provider,
                    record.model,
                    record.status,
                    record.metadata_json,
                ),
            )
        return record

    def get(self, conversation_id: str) -> Optional[ConversationRecord]:
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, title, created_at, updated_at, provider, model, status, metadata
            FROM conversations WHERE id = ?;
            """,
            (conversation_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        return ConversationRecord(
            id=row["id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            provider=row["provider"],
            model=row["model"],
            status=row["status"],
            metadata=json.loads(row["metadata"] or "{}"),
        )

    def list(self, limit: int = 50, offset: int = 0) -> list[ConversationRecord]:
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, title, created_at, updated_at, provider, model, status, metadata
            FROM conversations
            ORDER BY updated_at DESC
            LIMIT ? OFFSET ?;
            """,
            (limit, offset),
        )
        rows = cursor.fetchall()
        return [
            ConversationRecord(
                id=r["id"],
                title=r["title"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                provider=r["provider"],
                model=r["model"],
                status=r["status"],
                metadata=json.loads(r["metadata"] or "{}"),
            )
            for r in rows
        ]

    def update_title(self, conversation_id: str, new_title: str) -> bool:
        clean_title = InputValidator.sanitize_title(new_title)
        now = datetime.utcnow().isoformat()
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                UPDATE conversations
                SET title = ?, updated_at = ?
                WHERE id = ?;
                """,
                (clean_title, now, conversation_id),
            )
            return cursor.rowcount > 0

    def touch(self, conversation_id: str) -> None:
        now = datetime.utcnow().isoformat()
        with self.db.transaction() as cursor:
            cursor.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?;",
                (now, conversation_id),
            )

    def delete(self, conversation_id: str) -> bool:
        with self.db.transaction() as cursor:
            # Delete messages first (or handled via ON DELETE CASCADE)
            cursor.execute("DELETE FROM messages WHERE conversation_id = ?;", (conversation_id,))
            cursor.execute("DELETE FROM conversations WHERE id = ?;", (conversation_id,))
            return cursor.rowcount > 0

    def search(self, query: str, limit: int = 20) -> list[ConversationRecord]:
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, title, created_at, updated_at, provider, model, status, metadata
            FROM conversations
            WHERE title LIKE ?
            ORDER BY updated_at DESC
            LIMIT ?;
            """,
            (f"%{query}%", limit),
        )
        rows = cursor.fetchall()
        return [
            ConversationRecord(
                id=r["id"],
                title=r["title"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                provider=r["provider"],
                model=r["model"],
                status=r["status"],
                metadata=json.loads(r["metadata"] or "{}"),
            )
            for r in rows
        ]


class MessageRepository:
    """Data access repository for Messages."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def create(
        self,
        conversation_id: str,
        role: str,
        content: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        tokens_used: Optional[int] = None,
        metadata: Optional[dict[str, Any]] = None,
        message_id: Optional[str] = None,
    ) -> MessageRecord:
        mid = message_id or str(uuid4())
        valid_content = InputValidator.validate_message_content(content)
        now = datetime.utcnow().isoformat()
        meta = metadata or {}

        record = MessageRecord(
            id=mid,
            conversation_id=conversation_id,
            role=role,
            content=valid_content,
            created_at=now,
            provider=provider,
            model=model,
            tokens_used=tokens_used,
            metadata=meta,
        )

        with self.db.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content, created_at, provider, model, tokens_used, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.id,
                    record.conversation_id,
                    record.role,
                    record.content,
                    record.created_at,
                    record.provider,
                    record.model,
                    record.tokens_used,
                    record.metadata_json,
                ),
            )
            # Update parent conversation updated_at
            cursor.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?;",
                (now, conversation_id),
            )
        return record

    def list_for_conversation(
        self, conversation_id: str, limit: int = 100, offset: int = 0
    ) -> list[MessageRecord]:
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, conversation_id, role, content, created_at, provider, model, tokens_used, metadata
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
            LIMIT ? OFFSET ?;
            """,
            (conversation_id, limit, offset),
        )
        rows = cursor.fetchall()
        return [
            MessageRecord(
                id=r["id"],
                conversation_id=r["conversation_id"],
                role=r["role"],
                content=r["content"],
                created_at=r["created_at"],
                provider=r["provider"],
                model=r["model"],
                tokens_used=r["tokens_used"],
                metadata=json.loads(r["metadata"] or "{}"),
            )
            for r in rows
        ]

    def list_recent_for_conversation(
        self, conversation_id: str, limit: int = 100
    ) -> list[MessageRecord]:
        """Fetch the most recent N messages, sorted in chronological order."""
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, conversation_id, role, content, created_at, provider, model, tokens_used, metadata
            FROM (
                SELECT id, conversation_id, role, content, created_at, provider, model, tokens_used, metadata
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            )
            ORDER BY created_at ASC;
            """,
            (conversation_id, limit),
        )
        rows = cursor.fetchall()
        return [
            MessageRecord(
                id=r["id"],
                conversation_id=r["conversation_id"],
                role=r["role"],
                content=r["content"],
                created_at=r["created_at"],
                provider=r["provider"],
                model=r["model"],
                tokens_used=r["tokens_used"],
                metadata=json.loads(r["metadata"] or "{}"),
            )
            for r in rows
        ]

    def count_for_conversation(self, conversation_id: str) -> int:
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM messages WHERE conversation_id = ?;", (conversation_id,)
        )
        return cursor.fetchone()[0]

    def delete_for_conversation(self, conversation_id: str) -> int:
        with self.db.transaction() as cursor:
            cursor.execute("DELETE FROM messages WHERE conversation_id = ?;", (conversation_id,))
            return cursor.rowcount


class PersonalMemoryRepository:
    """Isolated repository for individual user personal memory."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def save(self, record: PersonalMemoryRecord) -> None:
        permissions.require(Permission.WRITE_PERSONAL_MEMORY)
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                INSERT OR REPLACE INTO personal_memory
                (id, user_id, memory_type, key, content, confidence, created_at, updated_at, source, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.id,
                    record.user_id,
                    record.memory_type,
                    record.key,
                    record.content,
                    record.confidence,
                    record.created_at,
                    record.updated_at,
                    record.source,
                    record.metadata_json,
                ),
            )

    def list_by_user(self, user_id: str, limit: int = 50) -> list[PersonalMemoryRecord]:
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, user_id, memory_type, key, content, confidence, created_at, updated_at, source, metadata
            FROM personal_memory
            WHERE user_id = ?
            ORDER BY updated_at DESC
            LIMIT ?;
            """,
            (user_id, limit),
        )
        rows = cursor.fetchall()
        return [
            PersonalMemoryRecord(
                id=r["id"],
                user_id=r["user_id"],
                memory_type=r["memory_type"],
                key=r["key"],
                content=r["content"],
                confidence=r["confidence"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                source=r["source"],
                metadata=json.loads(r["metadata"] or "{}"),
            )
            for r in rows
        ]

    def delete(self, record_id: str) -> bool:
        permissions.require(Permission.DELETE_PERSONAL_MEMORY)
        with self.db.transaction() as cursor:
            cursor.execute("DELETE FROM personal_memory WHERE id = ?;", (record_id,))
            return cursor.rowcount > 0


class GeneralKnowledgeRepository:
    """Independent repository for general reusable knowledge."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def save(self, record: GeneralKnowledgeRecord) -> None:
        permissions.require(Permission.WRITE_GENERAL_KNOWLEDGE)
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                INSERT OR REPLACE INTO general_knowledge
                (id, category, topic, title, content, verified, created_at, updated_at, source, tags, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.id,
                    record.category,
                    record.topic,
                    record.title,
                    record.content,
                    1 if record.verified else 0,
                    record.created_at,
                    record.updated_at,
                    record.source,
                    record.tags_json,
                    record.metadata_json,
                ),
            )

    def list_by_category(self, category: str, limit: int = 50) -> list[GeneralKnowledgeRecord]:
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, category, topic, title, content, verified, created_at, updated_at, source, tags, metadata
            FROM general_knowledge
            WHERE category = ?
            ORDER BY updated_at DESC
            LIMIT ?;
            """,
            (category, limit),
        )
        rows = cursor.fetchall()
        return [
            GeneralKnowledgeRecord(
                id=r["id"],
                category=r["category"],
                topic=r["topic"],
                title=r["title"],
                content=r["content"],
                verified=bool(r["verified"]),
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                source=r["source"],
                tags=json.loads(r["tags"] or "[]"),
                metadata=json.loads(r["metadata"] or "{}"),
            )
            for r in rows
        ]

    def search(self, query: str, limit: int = 20) -> list[GeneralKnowledgeRecord]:
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, category, topic, title, content, verified, created_at, updated_at, source, tags, metadata
            FROM general_knowledge
            WHERE title LIKE ? OR content LIKE ? OR topic LIKE ?
            ORDER BY verified DESC, updated_at DESC
            LIMIT ?;
            """,
            (f"%{query}%", f"%{query}%", f"%{query}%", limit),
        )
        rows = cursor.fetchall()
        return [
            GeneralKnowledgeRecord(
                id=r["id"],
                category=r["category"],
                topic=r["topic"],
                title=r["title"],
                content=r["content"],
                verified=bool(r["verified"]),
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                source=r["source"],
                tags=json.loads(r["tags"] or "[]"),
                metadata=json.loads(r["metadata"] or "{}"),
            )
            for r in rows
        ]


class BackgroundJobRepository:
    """Data access repository for background tasks."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def create(self, record: BackgroundJobRecord) -> None:
        with self.db.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO background_jobs
                (id, job_type, status, created_at, started_at, completed_at, retry_count, max_retries, error_message, payload, result)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record.id,
                    record.job_type,
                    record.status,
                    record.created_at,
                    record.started_at,
                    record.completed_at,
                    record.retry_count,
                    record.max_retries,
                    record.error_message,
                    record.payload_json,
                    record.result_json,
                ),
            )

    def update_status(
        self,
        job_id: str,
        status: str,
        started_at: Optional[str] = None,
        completed_at: Optional[str] = None,
        error_message: Optional[str] = None,
        result: Optional[dict[str, Any]] = None,
    ) -> None:
        with self.db.transaction() as cursor:
            fields = ["status = ?"]
            params: list[Any] = [status]
            if started_at is not None:
                fields.append("started_at = ?")
                params.append(started_at)
            if completed_at is not None:
                fields.append("completed_at = ?")
                params.append(completed_at)
            if error_message is not None:
                fields.append("error_message = ?")
                params.append(error_message)
            if result is not None:
                fields.append("result = ?")
                params.append(json.dumps(result))

            params.append(job_id)
            sql = f"UPDATE background_jobs SET {', '.join(fields)} WHERE id = ?;"
            cursor.execute(sql, tuple(params))

    def get(self, job_id: str) -> Optional[BackgroundJobRecord]:
        conn = self.db.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, job_type, status, created_at, started_at, completed_at, retry_count, max_retries, error_message, payload, result
            FROM background_jobs WHERE id = ?;
            """,
            (job_id,),
        )
        r = cursor.fetchone()
        if not r:
            return None
        return BackgroundJobRecord(
            id=r["id"],
            job_type=r["job_type"],
            status=r["status"],
            created_at=r["created_at"],
            started_at=r["started_at"],
            completed_at=r["completed_at"],
            retry_count=r["retry_count"],
            max_retries=r["max_retries"],
            error_message=r["error_message"],
            payload=json.loads(r["payload"] or "{}"),
            result=json.loads(r["result"] or "{}"),
        )
