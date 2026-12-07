"""Tests for SQLite database architecture, persistence, and integrity."""

from __future__ import annotations

import sqlite3
from pathlib import Path
import pytest

from void_ai.database.connection import DatabaseConnection
from void_ai.database.initialization import initialize_database
from void_ai.database.migrations import run_migrations
from void_ai.database.repositories import ConversationRepository, MessageRepository


@pytest.fixture
def temp_db(tmp_path: Path) -> DatabaseConnection:
    db_file = tmp_path / "test_void_ai.db"
    return initialize_database(db_file)


def test_database_initialization(temp_db: DatabaseConnection) -> None:
    assert temp_db.check_integrity() is True

    # Verify tables exist
    conn = temp_db.get_raw_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = {row[0] for row in cursor.fetchall()}

    expected_tables = {
        "conversations",
        "messages",
        "personal_memory",
        "general_knowledge",
        "ai_configurations",
        "background_jobs",
        "system_events",
        "training_datasets",
        "schema_migrations",
    }
    assert expected_tables.issubset(tables)


def test_database_persistence_across_reconnect(tmp_path: Path) -> None:
    db_file = tmp_path / "persistent_test.db"
    db1 = initialize_database(db_file)
    conv_repo1 = ConversationRepository(db1)
    record = conv_repo1.create(title="Survives Restart", provider="gemini", model="gemini-1.5-flash")
    db1.close()

    # Reopen brand new connection to the same file
    db2 = DatabaseConnection(db_file)
    conv_repo2 = ConversationRepository(db2)
    fetched = conv_repo2.get(record.id)
    assert fetched is not None
    assert fetched.title == "Survives Restart"
    assert fetched.provider == "gemini"
    db2.close()


def test_cascade_message_deletion(temp_db: DatabaseConnection) -> None:
    conv_repo = ConversationRepository(temp_db)
    msg_repo = MessageRepository(temp_db)

    conv = conv_repo.create(title="Parent Chat", provider="gemini", model="gemini-1.5-flash")
    msg1 = msg_repo.create(conversation_id=conv.id, role="user", content="Hello test")
    msg2 = msg_repo.create(conversation_id=conv.id, role="assistant", content="Hi user")

    assert msg_repo.count_for_conversation(conv.id) == 2

    # Delete conversation
    conv_repo.delete(conv.id)

    # Messages should be deleted
    assert msg_repo.count_for_conversation(conv.id) == 0


def test_live_backup(temp_db: DatabaseConnection, tmp_path: Path) -> None:
    conv_repo = ConversationRepository(temp_db)
    conv_repo.create(title="Backup Candidate", provider="openai", model="gpt-4o")

    backup_file = tmp_path / "backup_dest.sqlite"
    result_path = temp_db.backup(backup_file)

    assert result_path.exists()
    assert result_path.stat().st_size > 0

    # Verify backup is a valid SQLite DB with the record
    backup_db = DatabaseConnection(backup_file)
    backup_repo = ConversationRepository(backup_db)
    assert len(backup_repo.list()) == 1
    backup_db.close()
