"""Comprehensive test suite for the VOID Personal Memory Engine (Part 2 of 10).

Verifies all 18 test criteria and the exact 4-turn demonstration scenario.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from void_ai.config.settings import AppSettings
from void_ai.core.engine import VoidEngine
from void_ai.database.connection import DatabaseConnection
from void_ai.database.initialization import initialize_database
from void_ai.memory.memory_deduplicator import DuplicateAction, MemoryDeduplicator
from void_ai.memory.memory_extractor import MemoryExtractor
from void_ai.memory.memory_manager import MemoryManager
from void_ai.memory.memory_models import (
    CaptureMode,
    MemoryCategory,
    MemoryImportance,
    MemoryStatus,
    PersonalMemoryItem,
)
from void_ai.memory.memory_policy import MemoryPolicy
from void_ai.memory.memory_retriever import MemoryRetriever
from void_ai.providers.base import AIRequest, AIResponse


@pytest.fixture
def memory_env(tmp_path: Path):
    db_file = tmp_path / "test_memory.db"
    db = initialize_database(db_file)
    policy = MemoryPolicy(active_user_id="alice", enabled=True, capture_mode=CaptureMode.AUTOMATIC)
    mgr = MemoryManager(db=db, policy=policy)
    return db, mgr


# TEST 1: Create a new memory
def test_1_create_new_memory(memory_env) -> None:
    db, mgr = memory_env
    item = mgr.create_memory(
        user_id="alice",
        category=MemoryCategory.USER_PREFERENCES,
        title="Preferred Language",
        content="User prefers Python for AI development",
        importance=MemoryImportance.HIGH,
    )
    assert item.id.startswith("pm_")
    assert item.title == "Preferred Language"
    assert item.content == "User prefers Python for AI development"
    assert item.status == MemoryStatus.ACTIVE


# TEST 2: Retrieve an existing memory
def test_2_retrieve_existing_memory(memory_env) -> None:
    db, mgr = memory_env
    saved = mgr.create_memory(
        user_id="alice",
        category=MemoryCategory.USER_INSTRUCTIONS,
        title="Output Rule",
        content="Always include expected output with terminal commands",
        importance=MemoryImportance.CRITICAL,
    )
    fetched = mgr.repo.get(saved.id, user_id="alice")
    assert fetched is not None
    assert fetched.id == saved.id
    assert fetched.content == "Always include expected output with terminal commands"
    assert fetched.importance == MemoryImportance.CRITICAL


# TEST 3: Restart the application (persistence)
def test_3_persistence_across_restart(tmp_path: Path) -> None:
    db_file = tmp_path / "restart_test.db"
    db1 = initialize_database(db_file)
    mgr1 = MemoryManager(db=db1, policy=MemoryPolicy(active_user_id="alice"))
    saved = mgr1.create_memory(
        user_id="alice",
        category=MemoryCategory.PROJECT_DECISIONS,
        title="Database Choice",
        content="Selected SQLite WAL mode for local storage",
    )
    db1.close()

    # Reopen brand new instance pointing to same file
    db2 = DatabaseConnection(db_file)
    mgr2 = MemoryManager(db=db2, policy=MemoryPolicy(active_user_id="alice"))
    reloaded = mgr2.repo.get(saved.id, user_id="alice")
    assert reloaded is not None
    assert reloaded.title == "Database Choice"
    assert reloaded.content == "Selected SQLite WAL mode for local storage"
    db2.close()


# TEST 4: Exact duplicate detection
def test_4_exact_duplicate_avoided(memory_env) -> None:
    db, mgr = memory_env
    # Message 1
    created_1 = mgr.process_message("c1", "alice", "I prefer Python for desktop applications.")
    assert len(created_1) == 1

    # Message 2 identical
    created_2 = mgr.process_message("c2", "alice", "I prefer Python for desktop applications.")
    # Should not create duplicate
    assert len(created_2) == 0

    all_active = mgr.repo.list_records(user_id="alice", status=MemoryStatus.ACTIVE)
    assert len(all_active) == 1


# TEST 5 & 6: Update existing memory & preserve version history
def test_5_and_6_update_and_history(memory_env) -> None:
    db, mgr = memory_env
    original = mgr.create_memory(
        user_id="alice",
        category=MemoryCategory.ONGOING_PROJECTS,
        title="Project Configuration",
        content="Project uses PyQt5 for UI",
    )
    assert original.version == 1

    # User correction
    updated = mgr.update_memory(
        memory_id=original.id,
        user_id="alice",
        title="Project Configuration",
        content="Project uses PySide6 for UI",
        change_reason="Corrected UI library",
    )
    assert updated is not None
    assert updated.version == 2
    assert updated.content == "Project uses PySide6 for UI"

    # Verify history audit preserved previous version
    history = mgr.get_memory_history(original.id)
    assert len(history) == 1
    assert history[0].version == 1
    assert history[0].content == "Project uses PyQt5 for UI"
    assert history[0].change_reason == "Corrected UI library"


# TEST 7: Delete a memory
def test_7_delete_memory(memory_env) -> None:
    db, mgr = memory_env
    item = mgr.create_memory(
        user_id="alice",
        category=MemoryCategory.TEMPORARY_CONTEXT,
        title="Temporary Task",
        content="Test audio module today",
    )
    assert mgr.delete_memory(item.id, user_id="alice", permanent=False) is True

    # Should not appear in active records
    active = mgr.repo.list_records(user_id="alice", status=MemoryStatus.ACTIVE)
    assert not any(m.id == item.id for m in active)


# TEST 8: Search by category
def test_8_search_by_category(memory_env) -> None:
    db, mgr = memory_env
    mgr.create_memory("alice", MemoryCategory.USER_PREFERENCES, "P1", "Prefers dark mode")
    mgr.create_memory("alice", MemoryCategory.ONGOING_PROJECTS, "P2", "Developing VOID AI")

    prefs = mgr.repo.list_records("alice", category=MemoryCategory.USER_PREFERENCES)
    assert len(prefs) == 1
    assert prefs[0].title == "P1"


# TEST 9 & 10: Search keyword vs irrelevant query
def test_9_and_10_search_relevance(memory_env) -> None:
    db, mgr = memory_env
    mgr.create_memory("alice", MemoryCategory.USER_PREFERENCES, "Editor", "Prefers VS Code with dark theme")

    # Relevant query
    matches = mgr.retrieve_relevant_memories("alice", "What code editor or theme do I like?")
    assert len(matches) >= 1
    assert "VS Code" in matches[0].content

    # Irrelevant query
    irrelevant = mgr.retrieve_relevant_memories("alice", "Quantum physics black hole event horizon")
    assert len(irrelevant) == 0


# TEST 11: Disable automatic memory
def test_11_disable_memory_policy(memory_env) -> None:
    db, mgr = memory_env
    mgr.policy.enabled = False

    saved = mgr.process_message("c1", "alice", "My preferred database is PostgreSQL.")
    assert len(saved) == 0

    all_records = mgr.repo.list_records("alice")
    assert len(all_records) == 0


# TEST 12 & 13: Provider switch & Offline independence
def test_12_and_13_provider_independence_and_offline(memory_env) -> None:
    db, mgr = memory_env
    mgr.create_memory("alice", MemoryCategory.USER_PREFERENCES, "Lang", "User prefers Python")

    # Offline search works without network or AI model
    results = mgr.retrieve_relevant_memories("alice", "Python")
    assert len(results) == 1
    assert "Python" in results[0].content

    # Switching active provider in settings does not alter memory
    settings = AppSettings(active_provider="openai", active_model="gpt-4o")
    engine = VoidEngine(db=db, settings=settings, memory_manager=mgr)
    assert engine.provider_manager.get_active_provider().name == "openai"

    results_after = engine.memory_manager.retrieve_relevant_memories("alice", "Python")
    assert len(results_after) == 1


# TEST 14: Export memories to JSON and CSV
def test_14_export_memories(memory_env, tmp_path: Path) -> None:
    db, mgr = memory_env
    mgr.create_memory("alice", MemoryCategory.USER_PREFERENCES, "Export Test", "Content for export")

    json_path = tmp_path / "export.json"
    csv_path = tmp_path / "export.csv"

    mgr.export_memories("alice", "json", json_path)
    assert json_path.exists()
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["total_records"] == 1
    assert data["records"][0]["title"] == "Export Test"

    mgr.export_memories("alice", "csv", csv_path)
    assert csv_path.exists()
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
    assert len(reader) == 1
    assert reader[0]["title"] == "Export Test"


# TEST 15: Restore backup
def test_15_backup_and_restore(memory_env, tmp_path: Path) -> None:
    db, mgr = memory_env
    mgr.create_memory("alice", MemoryCategory.USER_PREFERENCES, "Backup Target", "Original content")

    backup_path = tmp_path / "mem_backup.json"
    mgr.backup("alice", backup_path)
    assert backup_path.exists()

    # Clear memories
    mgr.repo.delete_record(mgr.repo.list_records("alice")[0].id, "alice", soft=False)
    assert len(mgr.repo.list_records("alice")) == 0

    # Restore
    res = mgr.restore(backup_path, target_user_id="alice")
    assert res["status"] == "success"
    assert res["restored_records"] == 1

    restored = mgr.repo.list_records("alice")
    assert len(restored) == 1
    assert restored[0].title == "Backup Target"


# TEST 16: User isolation
def test_16_user_isolation(memory_env) -> None:
    db, mgr = memory_env
    mgr.create_memory("alice", MemoryCategory.USER_PREFERENCES, "Alice Secret", "Alice loves cryptography")
    mgr.create_memory("bob", MemoryCategory.USER_PREFERENCES, "Bob Secret", "Bob loves robotics")

    alice_mems = mgr.repo.list_records("alice")
    assert len(alice_mems) == 1
    assert alice_mems[0].title == "Alice Secret"

    bob_mems = mgr.repo.list_records("bob")
    assert len(bob_mems) == 1
    assert bob_mems[0].title == "Bob Secret"

    # Bob cannot retrieve Alice's memories
    retrieved = mgr.retrieve_relevant_memories("bob", "cryptography")
    assert len(retrieved) == 0


# TEST 17: Sensitive information protection
def test_17_sensitive_info_protection(memory_env) -> None:
    db, mgr = memory_env
    # Contains API key
    msg = "My secret OpenAI key is sk-1234567890abcdefghijklmnopq and password is MyP@ssw0rd123!"
    candidates = MemoryExtractor.extract_candidates(msg)
    assert len(candidates) == 1
    assert candidates[0].is_sensitive is True

    # Processing message should block storage
    saved = mgr.process_message("c1", "alice", msg)
    assert len(saved) == 0
    assert len(mgr.repo.list_records("alice")) == 0


# TEST 18 & DEMONSTRATION: The Exact 4-Turn Scenario from Section 25
def test_18_four_turn_demonstration_scenario(memory_env) -> None:
    """Demonstrates the exact sequence described in Section 25:
    1. Turn 1: 'My preferred programming language for desktop applications is Python.' -> Detect & store preference.
    2. Turn 2: 'Help me build a desktop application.' -> Retrieve stored preference.
    3. Turn 3: 'Actually, I want to use another programming language for this particular project.' -> Project exception without overwriting general preference.
    4. Turn 4: 'Which programming language do I usually prefer?' -> Retrieve original preference.
    """
    db, mgr = memory_env
    user_id = "alice"

    # Turn 1: User expresses stable general preference
    t1_text = "My preferred programming language for desktop applications is Python."
    t1_saved = mgr.process_message("conv_1", user_id, t1_text)
    assert len(t1_saved) == 1
    assert t1_saved[0].category == MemoryCategory.USER_PREFERENCES
    assert "Python" in t1_saved[0].content

    # Turn 2: User asks to build a desktop app -> VOID retrieves Python preference
    t2_query = "Help me build a desktop application."
    t2_retrieved = mgr.retrieve_relevant_memories(user_id, t2_query)
    assert len(t2_retrieved) >= 1
    assert any("Python" in m.content for m in t2_retrieved)
    context_block = mgr.format_memory_context(t2_retrieved)
    assert "Python" in context_block
    assert "[USER PREFERENCES" in context_block

    # Turn 3: User states a project-specific exception
    t3_text = "Actually, I want to use another programming language for this particular project."
    t3_saved = mgr.process_message("conv_1", user_id, t3_text)
    assert len(t3_saved) == 1
    # MUST be stored as PROJECT_DECISIONS or with project_scope
    assert t3_saved[0].category == MemoryCategory.PROJECT_DECISIONS

    # Verify that general preference for Python was NOT overwritten or deleted
    user_prefs = mgr.repo.list_records(user_id, category=MemoryCategory.USER_PREFERENCES, status=MemoryStatus.ACTIVE)
    assert len(user_prefs) == 1
    assert "Python" in user_prefs[0].content

    # Turn 4: User asks 'Which programming language do I usually prefer?' -> VOID retrieves original Python preference
    t4_query = "Which programming language do I usually prefer?"
    t4_retrieved = mgr.retrieve_relevant_memories(user_id, t4_query)
    assert len(t4_retrieved) >= 1
    # Top match is the general preference for Python
    assert t4_retrieved[0].category == MemoryCategory.USER_PREFERENCES
    assert "Python" in t4_retrieved[0].content
