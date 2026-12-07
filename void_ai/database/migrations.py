"""Database schema versioning and migrations runner for VOID AI."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from void_ai.database.connection import DatabaseConnection
from void_ai.diagnostics.logging_config import get_logger

logger = get_logger("database.migrations")

# Initial Schema definition separating distinct areas
MIGRATION_001_SQL = """
-- Schema migration metadata
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL,
    description TEXT NOT NULL
);

-- Area A: Conversations
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    metadata TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_conversations_updated ON conversations (updated_at DESC);

-- Messages belonging to conversations
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    provider TEXT,
    model TEXT,
    tokens_used INTEGER,
    metadata TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_messages_conv_created ON messages (conversation_id, created_at ASC);

-- Area B: Personal Memory (strictly individual user boundary)
CREATE TABLE IF NOT EXISTS personal_memory (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    memory_type TEXT NOT NULL,
    key TEXT NOT NULL,
    content TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 1.0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'conversation',
    metadata TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_personal_memory_user_key ON personal_memory (user_id, key);

-- Area C: General Knowledge (reusable, verified technical/world knowledge)
CREATE TABLE IF NOT EXISTS general_knowledge (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    topic TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'curated',
    tags TEXT NOT NULL DEFAULT '[]',
    metadata TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_general_knowledge_cat_topic ON general_knowledge (category, topic);

-- Area D: AI Configuration Key-Value Store
CREATE TABLE IF NOT EXISTS ai_configurations (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Area E: Background Jobs
CREATE TABLE IF NOT EXISTS background_jobs (
    id TEXT PRIMARY KEY,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    error_message TEXT,
    payload TEXT NOT NULL DEFAULT '{}',
    result TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_background_jobs_status ON background_jobs (status, created_at DESC);

-- Area F: System Events
CREATE TABLE IF NOT EXISTS system_events (
    id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    metadata TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_system_events_created ON system_events (created_at DESC);

-- Area G: Future Training Datasets (Part 7 architecture preview)
CREATE TABLE IF NOT EXISTS training_datasets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    sample_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL,
    metadata TEXT NOT NULL DEFAULT '{}'
);
"""

# Migration 002: Advanced Independent Personal Memory Engine (Part 2)
MIGRATION_002_SQL = """
-- Area B Extension: Advanced Personal Memory Records
CREATE TABLE IF NOT EXISTS personal_memory_records (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    importance TEXT NOT NULL DEFAULT 'normal',
    confidence REAL NOT NULL DEFAULT 1.0,
    privacy_level TEXT NOT NULL DEFAULT 'standard',
    status TEXT NOT NULL DEFAULT 'active',
    source TEXT NOT NULL DEFAULT 'conversation',
    source_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_accessed TEXT,
    expires_at TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    metadata TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_pmr_user_category ON personal_memory_records (user_id, category);
CREATE INDEX IF NOT EXISTS idx_pmr_user_status ON personal_memory_records (user_id, status);
CREATE INDEX IF NOT EXISTS idx_pmr_user_importance ON personal_memory_records (user_id, importance);
CREATE INDEX IF NOT EXISTS idx_pmr_updated ON personal_memory_records (updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_pmr_expires ON personal_memory_records (expires_at);

-- Personal Memory Version Audit History
CREATE TABLE IF NOT EXISTS personal_memory_history (
    id TEXT PRIMARY KEY,
    memory_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    category TEXT NOT NULL,
    importance TEXT NOT NULL,
    change_reason TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    modified_by TEXT NOT NULL DEFAULT 'system',
    FOREIGN KEY (memory_id) REFERENCES personal_memory_records(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_pmh_memory_version ON personal_memory_history (memory_id, version DESC);

-- Personal Memory Conflicts
CREATE TABLE IF NOT EXISTS personal_memory_conflicts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    existing_memory_id TEXT NOT NULL,
    new_content TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution_note TEXT
);

-- Seamless migration from v1 personal_memory table if rows exist
INSERT OR IGNORE INTO personal_memory_records (
    id, user_id, category, title, content, importance, confidence, privacy_level, status, source, created_at, updated_at, version, metadata
)
SELECT id, user_id, 'user_preferences', key, content, 'normal', confidence, 'standard', 'active', source, created_at, updated_at, 1, metadata
FROM personal_memory
WHERE id NOT IN (SELECT id FROM personal_memory_records);
"""

MIGRATIONS: list[tuple[int, str, str]] = [
    (1, "Initial foundation schema across all seven distinct subsystems", MIGRATION_001_SQL),
    (2, "Advanced independent personal memory engine tables and history audit", MIGRATION_002_SQL),
]


def run_migrations(db: DatabaseConnection) -> None:
    """Execute all pending database migrations in an atomic transaction."""
    with db.transaction() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL,
                description TEXT NOT NULL
            );
            """
        )

        cursor.execute("SELECT version FROM schema_migrations;")
        applied_versions = {row[0] for row in cursor.fetchall()}

        for version, description, sql in MIGRATIONS:
            if version not in applied_versions:
                logger.info(f"Applying migration v{version}: {description}")
                cursor.executescript(sql)
                cursor.execute(
                    """
                    INSERT INTO schema_migrations (version, applied_at, description)
                    VALUES (?, ?, ?);
                    """,
                    (version, datetime.utcnow().isoformat(), description),
                )
                logger.info(f"Migration v{version} applied successfully.")
