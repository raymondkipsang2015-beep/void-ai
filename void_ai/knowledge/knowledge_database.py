"""Dedicated, independent SQLite database engine for VOID General Knowledge (Memory System B).

Completely decoupled from Personal Memory (void_ai.db).
Uses SQLite WAL mode, FTS5 full-text search indexing, relational categories,
version tracking, and transactional conflict recording.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Generator, List, Optional, Tuple
from uuid import uuid4

from void_ai.config.environment import find_project_root
from void_ai.config.settings import get_settings
from void_ai.diagnostics.logging_config import get_logger
from void_ai.knowledge.knowledge_models import (
    CANONICAL_CATEGORY_DEFINITIONS,
    CanonicalCategory,
    KnowledgeCategoryRecord,
    KnowledgeConflictRecord,
    KnowledgeHistoryRecord,
    KnowledgeRecord,
    KnowledgeRelationRecord,
    KnowledgeStats,
    VerificationStatus,
)

logger = get_logger("knowledge.database")


class KnowledgeDatabase:
    """Manages the dedicated general knowledge SQLite database (void_knowledge.db)."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        if db_path is not None:
            self.db_path = Path(db_path)
        else:
            self.db_path = get_settings().knowledge_database_path

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self.fts_enabled = True
        self._init_database()

    def _get_connection(self) -> sqlite3.Connection:
        """Get or initialize a thread-local SQLite connection."""
        conn = getattr(self._local, "connection", None)
        if conn is None:
            conn = sqlite3.connect(
                str(self.db_path),
                timeout=10.0,
                check_same_thread=False,
                isolation_level=None,  # Autocommit mode; manual transactions via BEGIN
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            self._local.connection = conn
        return conn

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Cursor, None, None]:
        """Context manager executing block inside an atomic SQLite transaction."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE;")
        try:
            yield cursor
            cursor.execute("COMMIT;")
        except Exception:
            cursor.execute("ROLLBACK;")
            raise
        finally:
            cursor.close()

    def close(self) -> None:
        """Close connection for current thread."""
        conn = getattr(self._local, "connection", None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
            self._local.connection = None

    def _init_database(self) -> None:
        """Create tables, indexes, FTS5 virtual table, and seed canonical categories."""
        conn = self._get_connection()
        cursor = conn.cursor()

        # 1. Categories Table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_categories (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                slug TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL,
                parent_id TEXT,
                is_canonical INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (parent_id) REFERENCES knowledge_categories(slug) ON DELETE SET NULL
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_categories_slug ON knowledge_categories(slug);")

        # 2. General Knowledge Records (Memory System B, IDs: gk_*)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_records (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                subject TEXT NOT NULL,
                category TEXT NOT NULL,
                subcategory TEXT DEFAULT '',
                keywords TEXT DEFAULT '[]',
                source TEXT NOT NULL,
                source_url TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'unverified',
                confidence REAL NOT NULL DEFAULT 0.8,
                importance INTEGER NOT NULL DEFAULT 3,
                version INTEGER NOT NULL DEFAULT 1,
                related_ids TEXT DEFAULT '[]',
                metadata TEXT DEFAULT '{}',
                is_active INTEGER NOT NULL DEFAULT 1
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_category ON knowledge_records(category);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_subject ON knowledge_records(subject);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_status ON knowledge_records(verification_status);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_active ON knowledge_records(is_active);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_updated ON knowledge_records(updated_at);")

        # 3. Knowledge Version History
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_history (
                id TEXT PRIMARY KEY,
                record_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                subject TEXT NOT NULL,
                category TEXT NOT NULL,
                subcategory TEXT,
                source TEXT,
                source_url TEXT,
                verification_status TEXT,
                confidence REAL,
                change_summary TEXT,
                changed_at TEXT NOT NULL,
                changed_by TEXT DEFAULT 'system',
                FOREIGN KEY (record_id) REFERENCES knowledge_records(id) ON DELETE CASCADE
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_history_record ON knowledge_history(record_id);")

        # 4. Knowledge Conflicts / Disputes
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_conflicts (
                id TEXT PRIMARY KEY,
                record_id TEXT NOT NULL,
                conflicting_claim TEXT NOT NULL,
                source_a TEXT NOT NULL,
                source_b TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                resolved_at TEXT,
                FOREIGN KEY (record_id) REFERENCES knowledge_records(id) ON DELETE CASCADE
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_conflicts_rec ON knowledge_conflicts(record_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_conflicts_status ON knowledge_conflicts(status);")

        # 5. Knowledge Relations
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_relations (
                id TEXT PRIMARY KEY,
                source_record_id TEXT NOT NULL,
                target_record_id TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (source_record_id) REFERENCES knowledge_records(id) ON DELETE CASCADE,
                FOREIGN KEY (target_record_id) REFERENCES knowledge_records(id) ON DELETE CASCADE
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_rel_source ON knowledge_relations(source_record_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_gk_rel_target ON knowledge_relations(target_record_id);")

        # 6. SQLite FTS5 Full-Text Search
        try:
            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                    record_id UNINDEXED,
                    title,
                    content,
                    subject,
                    keywords,
                    tokenize = 'porter unicode61'
                );
            """)

            # Triggers to keep FTS table synchronized with knowledge_records
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS trg_gk_ai AFTER INSERT ON knowledge_records
                BEGIN
                    INSERT INTO knowledge_fts(record_id, title, content, subject, keywords)
                    VALUES (new.id, new.title, new.content, new.subject, new.keywords);
                END;
            """)
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS trg_gk_ad AFTER DELETE ON knowledge_records
                BEGIN
                    DELETE FROM knowledge_fts WHERE record_id = old.id;
                END;
            """)
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS trg_gk_au AFTER UPDATE ON knowledge_records
                BEGIN
                    DELETE FROM knowledge_fts WHERE record_id = old.id;
                    INSERT INTO knowledge_fts(record_id, title, content, subject, keywords)
                    VALUES (new.id, new.title, new.content, new.subject, new.keywords);
                END;
            """)
            self.fts_enabled = True
        except Exception as fts_err:
            logger.warning(f"FTS5 initialization warning (will use standard indexing): {fts_err}")
            self.fts_enabled = False

        # 7. Seed Canonical Categories
        now = datetime.utcnow().isoformat()
        for slug, name, desc, parent in CANONICAL_CATEGORY_DEFINITIONS:
            cursor.execute("""
                INSERT OR IGNORE INTO knowledge_categories (id, name, slug, description, parent_id, is_canonical, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?);
            """, (f"cat_{slug}", name, slug, desc, parent, now))

        cursor.close()
        logger.info(f"Initialized VOID General Knowledge Database at {self.db_path} (FTS5: {self.fts_enabled})")

    # -------------------------------------------------------------------------
    # RECORD CRUD
    # -------------------------------------------------------------------------

    def save_record(self, record: KnowledgeRecord) -> KnowledgeRecord:
        """Insert or replace a general knowledge record."""
        now = datetime.utcnow().isoformat()
        if not record.id:
            record.id = f"gk_{uuid4().hex[:16]}"
        if not record.created_at:
            record.created_at = now
        if not record.updated_at:
            record.updated_at = now

        status_str = (
            record.verification_status.value
            if hasattr(record.verification_status, "value")
            else str(record.verification_status)
        )

        with self.transaction() as cursor:
            cursor.execute("""
                INSERT INTO knowledge_records (
                    id, title, content, subject, category, subcategory, keywords,
                    source, source_url, created_at, updated_at, verification_status,
                    confidence, importance, version, related_ids, metadata, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                record.id,
                record.title,
                record.content,
                record.subject,
                record.category.lower().strip(),
                record.subcategory.strip(),
                json.dumps(record.keywords or []),
                record.source,
                record.source_url,
                record.created_at,
                record.updated_at,
                status_str,
                float(record.confidence),
                int(record.importance),
                int(record.version),
                json.dumps(record.related_ids or []),
                json.dumps(record.metadata or {}),
                1 if record.is_active else 0,
            ))

        logger.info(f"Saved knowledge record '{record.title}' (ID: {record.id}, Category: {record.category})")
        return record

    def get_record(self, record_id: str) -> Optional[KnowledgeRecord]:
        """Fetch a single knowledge record by ID."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM knowledge_records WHERE id = ?;", (record_id,))
        row = cursor.fetchone()
        cursor.close()
        return self._row_to_record(row) if row else None

    def update_record(
        self,
        record: KnowledgeRecord,
        change_summary: str = "Updated content",
        changed_by: str = "user",
    ) -> KnowledgeRecord:
        """Update a record, archiving previous state into knowledge_history."""
        existing = self.get_record(record.id)
        if not existing:
            return self.save_record(record)

        now = datetime.utcnow().isoformat()

        with self.transaction() as cursor:
            # 1. Archive current version to knowledge_history
            hist_id = f"gkh_{uuid4().hex[:16]}"
            cursor.execute("""
                INSERT INTO knowledge_history (
                    id, record_id, version, title, content, subject, category,
                    subcategory, source, source_url, verification_status, confidence,
                    change_summary, changed_at, changed_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                hist_id,
                existing.id,
                existing.version,
                existing.title,
                existing.content,
                existing.subject,
                existing.category,
                existing.subcategory,
                existing.source,
                existing.source_url,
                (
                    existing.verification_status.value
                    if hasattr(existing.verification_status, "value")
                    else str(existing.verification_status)
                ),
                existing.confidence,
                change_summary,
                now,
                changed_by,
            ))

            # 2. Update record with incremented version
            new_version = existing.version + 1
            record.version = new_version
            record.updated_at = now
            status_str = (
                record.verification_status.value
                if hasattr(record.verification_status, "value")
                else str(record.verification_status)
            )

            cursor.execute("""
                UPDATE knowledge_records SET
                    title = ?,
                    content = ?,
                    subject = ?,
                    category = ?,
                    subcategory = ?,
                    keywords = ?,
                    source = ?,
                    source_url = ?,
                    updated_at = ?,
                    verification_status = ?,
                    confidence = ?,
                    importance = ?,
                    version = ?,
                    related_ids = ?,
                    metadata = ?,
                    is_active = ?
                WHERE id = ?;
            """, (
                record.title,
                record.content,
                record.subject,
                record.category.lower().strip(),
                record.subcategory.strip(),
                json.dumps(record.keywords or []),
                record.source,
                record.source_url,
                record.updated_at,
                status_str,
                float(record.confidence),
                int(record.importance),
                record.version,
                json.dumps(record.related_ids or []),
                json.dumps(record.metadata or {}),
                1 if record.is_active else 0,
                record.id,
            ))

        logger.info(f"Updated knowledge record {record.id} to version {record.version} ('{change_summary}')")
        return record

    def delete_record(self, record_id: str, hard_delete: bool = False) -> bool:
        """Delete a record (soft delete by default, or hard removal)."""
        with self.transaction() as cursor:
            if hard_delete:
                cursor.execute("DELETE FROM knowledge_records WHERE id = ?;", (record_id,))
                deleted = cursor.rowcount > 0
            else:
                now = datetime.utcnow().isoformat()
                cursor.execute(
                    "UPDATE knowledge_records SET is_active = 0, updated_at = ? WHERE id = ?;",
                    (now, record_id),
                )
                deleted = cursor.rowcount > 0

        logger.info(f"Deleted knowledge record {record_id} (hard_delete={hard_delete}, result={deleted})")
        return deleted

    def list_records(
        self,
        category: Optional[str] = None,
        verification_status: Optional[str] = None,
        subject: Optional[str] = None,
        is_active: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeRecord], int]:
        """List knowledge records with filtering and pagination."""
        conn = self._get_connection()
        cursor = conn.cursor()

        clauses = ["is_active = ?"]
        params: list[Any] = [1 if is_active else 0]

        if category and category.strip() and category.strip().lower() != "all":
            clauses.append("category = ?")
            params.append(category.strip().lower())

        if verification_status and verification_status.strip() and verification_status.strip().lower() != "all":
            clauses.append("verification_status = ?")
            params.append(verification_status.strip().lower())

        if subject and subject.strip():
            clauses.append("subject LIKE ?")
            params.append(f"%{subject.strip()}%")

        where_sql = " AND ".join(clauses)

        # Count total matches
        cursor.execute(f"SELECT COUNT(*) FROM knowledge_records WHERE {where_sql};", params)
        total_count = cursor.fetchone()[0]

        # Fetch page
        query_sql = f"""
            SELECT * FROM knowledge_records
            WHERE {where_sql}
            ORDER BY updated_at DESC
            LIMIT ? OFFSET ?;
        """
        params.extend([limit, offset])
        cursor.execute(query_sql, params)
        rows = cursor.fetchall()
        cursor.close()

        records = [self._row_to_record(r) for r in rows]
        return records, total_count

    # -------------------------------------------------------------------------
    # SEARCH OPERATIONS
    # -------------------------------------------------------------------------

    def search_keyword(
        self,
        query: str,
        category: Optional[str] = None,
        verification_status: Optional[str] = None,
        limit: int = 20,
    ) -> list[KnowledgeRecord]:
        """Search records using SQL LIKE fallback."""
        conn = self._get_connection()
        cursor = conn.cursor()

        tokens = [t.strip().lower() for t in query.split() if len(t.strip()) > 1]
        if not tokens:
            tokens = [query.strip().lower()]

        clauses = ["is_active = 1"]
        params: list[Any] = []

        if category and category.strip().lower() != "all":
            clauses.append("category = ?")
            params.append(category.strip().lower())

        if verification_status and verification_status.strip().lower() != "all":
            clauses.append("verification_status = ?")
            params.append(verification_status.strip().lower())

        # Match all tokens against title, content, or subject
        token_clauses = []
        for token in tokens:
            token_clauses.append("(title LIKE ? OR content LIKE ? OR subject LIKE ? OR keywords LIKE ?)")
            pat = f"%{token}%"
            params.extend([pat, pat, pat, pat])

        if token_clauses:
            clauses.append(f"({' AND '.join(token_clauses)})")

        where_sql = " AND ".join(clauses)
        sql = f"""
            SELECT * FROM knowledge_records
            WHERE {where_sql}
            ORDER BY importance DESC, updated_at DESC
            LIMIT ?;
        """
        params.append(limit)
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        cursor.close()
        return [self._row_to_record(r) for r in rows]

    def search_fts(
        self,
        query: str,
        category: Optional[str] = None,
        verification_status: Optional[str] = None,
        limit: int = 20,
    ) -> list[tuple[KnowledgeRecord, float]]:
        """Perform full-text search with BM25 ranking via SQLite FTS5."""
        if not self.fts_enabled:
            records = self.search_keyword(query, category=category, verification_status=verification_status, limit=limit)
            return [(r, 1.0) for r in records]

        conn = self._get_connection()
        cursor = conn.cursor()

        # Sanitize query for FTS5 (strip punctuation that breaks FTS syntax)
        cleaned_tokens = [
            f'"{w}"' for w in query.replace('"', "").replace("'", "").replace("*", "").split()
            if len(w) > 1
        ]
        if not cleaned_tokens:
            return []

        fts_query = " OR ".join(cleaned_tokens)

        clauses = ["r.is_active = 1"]
        params: list[Any] = [fts_query]

        if category and category.strip().lower() != "all":
            clauses.append("r.category = ?")
            params.append(category.strip().lower())

        if verification_status and verification_status.strip().lower() != "all":
            clauses.append("r.verification_status = ?")
            params.append(verification_status.strip().lower())

        where_sql = " AND ".join(clauses)
        sql = f"""
            SELECT r.*, f.rank AS fts_rank
            FROM knowledge_fts f
            JOIN knowledge_records r ON f.record_id = r.id
            WHERE knowledge_fts MATCH ? AND {where_sql}
            ORDER BY f.rank
            LIMIT ?;
        """
        params.append(limit)

        try:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            cursor.close()
            results: list[tuple[KnowledgeRecord, float]] = []
            for row in rows:
                rec = self._row_to_record(row)
                # FTS rank in SQLite is negative where more negative is better match
                rank_raw = row["fts_rank"] if "fts_rank" in row.keys() else -1.0
                score = abs(float(rank_raw))
                results.append((rec, score))
            return results
        except Exception as e:
            logger.warning(f"FTS5 query failed ('{fts_query}'): {e}. Falling back to LIKE.")
            records = self.search_keyword(query, category=category, verification_status=verification_status, limit=limit)
            return [(r, 0.5) for r in records]

    # -------------------------------------------------------------------------
    # CATEGORIES & RELATIONS
    # -------------------------------------------------------------------------

    def list_categories(self) -> list[KnowledgeCategoryRecord]:
        """Retrieve all defined knowledge categories."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM knowledge_categories ORDER BY is_canonical DESC, name ASC;")
        rows = cursor.fetchall()
        cursor.close()
        return [
            KnowledgeCategoryRecord(
                id=r["id"],
                name=r["name"],
                slug=r["slug"],
                description=r["description"],
                parent_id=r["parent_id"],
                is_canonical=bool(r["is_canonical"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def add_category(
        self,
        name: str,
        slug: str,
        description: str = "",
        parent_id: Optional[str] = None,
        is_canonical: bool = False,
    ) -> KnowledgeCategoryRecord:
        """Add a custom knowledge category."""
        clean_slug = slug.strip().lower().replace(" ", "_")
        now = datetime.utcnow().isoformat()
        cat_id = f"cat_{clean_slug}"
        with self.transaction() as cursor:
            cursor.execute("""
                INSERT OR REPLACE INTO knowledge_categories (
                    id, name, slug, description, parent_id, is_canonical, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """, (cat_id, name.strip(), clean_slug, description.strip(), parent_id, 1 if is_canonical else 0, now))

        return KnowledgeCategoryRecord(
            id=cat_id,
            name=name.strip(),
            slug=clean_slug,
            description=description.strip(),
            parent_id=parent_id,
            is_canonical=is_canonical,
            created_at=now,
        )

    def add_relation(
        self, source_record_id: str, target_record_id: str, relation_type: str
    ) -> KnowledgeRelationRecord:
        """Establish a conceptual link between two knowledge entries."""
        now = datetime.utcnow().isoformat()
        rel_id = f"rel_{uuid4().hex[:16]}"
        with self.transaction() as cursor:
            cursor.execute("""
                INSERT INTO knowledge_relations (id, source_record_id, target_record_id, relation_type, created_at)
                VALUES (?, ?, ?, ?, ?);
            """, (rel_id, source_record_id, target_record_id, relation_type, now))

            # Also update related_ids on source record
            cursor.execute("SELECT related_ids FROM knowledge_records WHERE id = ?;", (source_record_id,))
            row = cursor.fetchone()
            if row:
                r_ids = json.loads(row["related_ids"] or "[]")
                if target_record_id not in r_ids:
                    r_ids.append(target_record_id)
                    cursor.execute(
                        "UPDATE knowledge_records SET related_ids = ? WHERE id = ?;",
                        (json.dumps(r_ids), source_record_id),
                    )

        return KnowledgeRelationRecord(
            id=rel_id,
            source_record_id=source_record_id,
            target_record_id=target_record_id,
            relation_type=relation_type,
            created_at=now,
        )

    def get_related_records(self, record_id: str) -> list[KnowledgeRecord]:
        """Fetch all records linked to the given knowledge record."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT r.* FROM knowledge_records r
            JOIN knowledge_relations rel ON r.id = rel.target_record_id
            WHERE rel.source_record_id = ? AND r.is_active = 1
            UNION
            SELECT r.* FROM knowledge_records r
            JOIN knowledge_relations rel ON r.id = rel.source_record_id
            WHERE rel.target_record_id = ? AND r.is_active = 1;
        """, (record_id, record_id))
        rows = cursor.fetchall()
        cursor.close()
        return [self._row_to_record(r) for r in rows]

    # -------------------------------------------------------------------------
    # VERSION HISTORY & CONFLICTS
    # -------------------------------------------------------------------------

    def get_history_for_record(self, record_id: str) -> list[KnowledgeHistoryRecord]:
        """Fetch audit trail of changes for a knowledge record."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM knowledge_history
            WHERE record_id = ?
            ORDER BY version DESC;
        """, (record_id,))
        rows = cursor.fetchall()
        cursor.close()
        return [
            KnowledgeHistoryRecord(
                id=r["id"],
                record_id=r["record_id"],
                version=r["version"],
                title=r["title"],
                content=r["content"],
                subject=r["subject"],
                category=r["category"],
                subcategory=r["subcategory"] or "",
                source=r["source"] or "",
                source_url=r["source_url"] or "",
                verification_status=r["verification_status"] or "",
                confidence=float(r["confidence"] or 0.0),
                change_summary=r["change_summary"] or "",
                changed_at=r["changed_at"],
                changed_by=r["changed_by"] or "system",
            )
            for r in rows
        ]

    def record_conflict(
        self,
        record_id: str,
        conflicting_claim: str,
        source_a: str,
        source_b: str,
        notes: str = "",
    ) -> KnowledgeConflictRecord:
        """Record an explicit factual dispute or contradictory claim between sources."""
        now = datetime.utcnow().isoformat()
        conf_id = f"conf_{uuid4().hex[:16]}"
        with self.transaction() as cursor:
            cursor.execute("""
                INSERT INTO knowledge_conflicts (
                    id, record_id, conflicting_claim, source_a, source_b, status, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?);
            """, (conf_id, record_id, conflicting_claim, source_a, source_b, notes, now))

            # Mark the record itself as DISPUTED
            cursor.execute(
                "UPDATE knowledge_records SET verification_status = 'disputed', updated_at = ? WHERE id = ?;",
                (now, record_id),
            )

        logger.warning(f"Recorded factual conflict on record {record_id} between '{source_a}' and '{source_b}'")
        return KnowledgeConflictRecord(
            id=conf_id,
            record_id=record_id,
            conflicting_claim=conflicting_claim,
            source_a=source_a,
            source_b=source_b,
            status="active",
            notes=notes,
            created_at=now,
        )

    def get_conflicts_for_record(self, record_id: str) -> list[KnowledgeConflictRecord]:
        """Fetch all recorded conflicts for a record."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM knowledge_conflicts WHERE record_id = ? ORDER BY created_at DESC;", (record_id,))
        rows = cursor.fetchall()
        cursor.close()
        return [
            KnowledgeConflictRecord(
                id=r["id"],
                record_id=r["record_id"],
                conflicting_claim=r["conflicting_claim"],
                source_a=r["source_a"],
                source_b=r["source_b"],
                status=r["status"],
                notes=r["notes"] or "",
                created_at=r["created_at"],
                resolved_at=r["resolved_at"],
            )
            for r in rows
        ]

    def resolve_conflict(self, conflict_id: str, notes: str = "") -> bool:
        """Mark a conflict as resolved."""
        now = datetime.utcnow().isoformat()
        with self.transaction() as cursor:
            cursor.execute("""
                UPDATE knowledge_conflicts
                SET status = 'resolved', notes = ?, resolved_at = ?
                WHERE id = ?;
            """, (notes, now, conflict_id))
            return cursor.rowcount > 0

    # -------------------------------------------------------------------------
    # METRICS & STATS
    # -------------------------------------------------------------------------

    def get_stats(self) -> KnowledgeStats:
        """Calculate real-time database counts and verification breakdown."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM knowledge_records WHERE is_active = 1;")
        total_records = cursor.fetchone()[0]

        cursor.execute("""
            SELECT verification_status, COUNT(*) FROM knowledge_records
            WHERE is_active = 1
            GROUP BY verification_status;
        """)
        status_counts = {r[0]: r[1] for r in cursor.fetchall()}

        cursor.execute("SELECT COUNT(*) FROM knowledge_categories;")
        categories_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM knowledge_conflicts WHERE status = 'active';")
        total_conflicts = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM knowledge_history;")
        total_versions = cursor.fetchone()[0]

        cursor.close()

        return KnowledgeStats(
            total_records=total_records,
            verified_count=status_counts.get("verified", 0),
            unverified_count=status_counts.get("unverified", 0),
            pending_count=status_counts.get("pending", 0),
            disputed_count=status_counts.get("disputed", 0),
            outdated_count=status_counts.get("outdated", 0),
            rejected_count=status_counts.get("rejected", 0),
            categories_count=categories_count,
            total_conflicts=total_conflicts,
            total_versions=total_versions,
        )

    # -------------------------------------------------------------------------
    # BACKUP & RESTORATION
    # -------------------------------------------------------------------------

    def backup_database(self, destination: Path) -> Path:
        """Create a consistent online SQLite backup of the knowledge database."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        conn = self._get_connection()
        dest_conn = sqlite3.connect(str(destination))
        try:
            with dest_conn:
                conn.backup(dest_conn, pages=100)
            logger.info(f"Knowledge database backed up successfully to {destination}")
            return destination
        finally:
            dest_conn.close()

    def restore_database(self, backup_path: Path) -> bool:
        """Safely restore the knowledge database from a backup file.

        Verifies the backup file's SQLite integrity before replacing the active DB.
        Never destroys or corrupts the live database on failed restoration.
        """
        if not backup_path.exists():
            raise FileNotFoundError(f"Backup file not found at {backup_path}")

        # 1. Verify backup file integrity
        test_conn = sqlite3.connect(str(backup_path))
        try:
            cur = test_conn.cursor()
            cur.execute("PRAGMA integrity_check;")
            res = cur.fetchone()[0]
            if res != "ok":
                raise ValueError(f"Backup file integrity check failed: {res}")

            # Verify presence of knowledge_records table
            cur.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='knowledge_records';")
            if cur.fetchone()[0] == 0:
                raise ValueError("Backup file is missing required table 'knowledge_records'")
        finally:
            test_conn.close()

        # 2. Close active connection
        self.close()

        # 3. Safe atomic replacement with rollback backup
        temp_active_backup = self.db_path.with_suffix(".active_temp_bak")
        try:
            if self.db_path.exists():
                shutil.copy2(self.db_path, temp_active_backup)

            shutil.copy2(backup_path, self.db_path)

            # Re-init and verify restored file
            self._init_database()
            if temp_active_backup.exists():
                temp_active_backup.unlink()

            logger.info(f"Restored knowledge database successfully from {backup_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to restore knowledge database: {e}. Rolling back...")
            if temp_active_backup.exists():
                shutil.copy2(temp_active_backup, self.db_path)
                temp_active_backup.unlink()
            raise

    # -------------------------------------------------------------------------
    # INTERNAL HELPERS
    # -------------------------------------------------------------------------

    def _row_to_record(self, row: sqlite3.Row) -> KnowledgeRecord:
        """Convert a SQLite row to KnowledgeRecord instance."""
        try:
            status = VerificationStatus(row["verification_status"])
        except Exception:
            status = VerificationStatus.UNVERIFIED

        return KnowledgeRecord(
            id=row["id"],
            title=row["title"],
            content=row["content"],
            subject=row["subject"],
            category=row["category"],
            subcategory=row["subcategory"] or "",
            keywords=json.loads(row["keywords"] or "[]"),
            source=row["source"],
            source_url=row["source_url"] or "",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            verification_status=status,
            confidence=float(row["confidence"]),
            importance=int(row["importance"]),
            version=int(row["version"]),
            related_ids=json.loads(row["related_ids"] or "[]"),
            metadata=json.loads(row["metadata"] or "{}"),
            is_active=bool(row["is_active"]),
        )


_GLOBAL_KNOWLEDGE_DB: Optional[KnowledgeDatabase] = None


def get_knowledge_db(db_path: Optional[Path] = None) -> KnowledgeDatabase:
    """Singleton getter for KnowledgeDatabase."""
    global _GLOBAL_KNOWLEDGE_DB
    if db_path is not None:
        if _GLOBAL_KNOWLEDGE_DB is None or _GLOBAL_KNOWLEDGE_DB.db_path.resolve() != db_path.resolve():
            return KnowledgeDatabase(db_path)
    if _GLOBAL_KNOWLEDGE_DB is None:
        _GLOBAL_KNOWLEDGE_DB = KnowledgeDatabase()
    return _GLOBAL_KNOWLEDGE_DB
