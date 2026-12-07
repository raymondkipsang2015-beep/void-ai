"""Tests for security, key sanitization, input validation, and memory isolation."""

from __future__ import annotations

from pathlib import Path
import pytest

from void_ai.database.connection import DatabaseConnection
from void_ai.database.initialization import initialize_database
from void_ai.knowledge.knowledge_base import KnowledgeBaseService
from void_ai.memory.personal_memory import PersonalMemoryService
from void_ai.security.permissions import Permission, PermissionDeniedError, PermissionManager
from void_ai.security.secrets import SecretManager, mask_secret
from void_ai.security.validation import InputValidator, ValidationError


def test_secret_sanitization() -> None:
    sm = SecretManager()
    sm.set_secret("TEST_API_KEY", "AIzaSySecretTokenValue1234567890")

    dirty_log = "Error connecting with key AIzaSySecretTokenValue1234567890 to service"
    clean_log = sm.sanitize_text(dirty_log)

    assert "AIzaSySecretTokenValue1234567890" not in clean_log
    assert "[REDACTED" in clean_log


def test_input_validation() -> None:
    # Valid identifier
    assert InputValidator.validate_identifier("user_123-abc") == "user_123-abc"

    # Invalid identifier with special characters
    with pytest.raises(ValidationError):
        InputValidator.validate_identifier("user; DROP TABLE conversations;--")

    # Empty message rejection
    with pytest.raises(ValidationError):
        InputValidator.validate_message_content("   ")

    # URL validation
    assert InputValidator.validate_url("http://localhost:11434/v1") == "http://localhost:11434/v1"
    with pytest.raises(ValidationError):
        InputValidator.validate_url("ftp://malicious.host/v1")


def test_dual_memory_isolation_and_permissions(tmp_path: Path) -> None:
    db = initialize_database(tmp_path / "memory_isolation.db")
    pm = PersonalMemoryService(db)
    gk = KnowledgeBaseService(db)

    # 1. Store user A's personal fact
    user_a_fact = pm.store_fact(
        user_id="user_alice",
        key="project_focus",
        content="Alice is building an offline aerospace simulator.",
    )
    assert user_a_fact.id.startswith("pm_")

    # 2. Store general reusable knowledge
    gk_entry = gk.add_knowledge(
        category="science",
        topic="Orbital Mechanics",
        title="Kepler's Laws of Planetary Motion",
        content="The orbit of a planet is an ellipse with the Sun at one of the two foci.",
    )
    assert gk_entry.id.startswith("gk_")

    # 3. Verify user B cannot see user A's personal memory
    user_b_memories = pm.get_user_memories(user_id="user_bob")
    assert len(user_b_memories) == 0

    # 4. Verify user A sees their own memory
    user_a_memories = pm.get_user_memories(user_id="user_alice")
    assert len(user_a_memories) == 1
    assert user_a_memories[0].content == "Alice is building an offline aerospace simulator."

    # 5. Verify General Knowledge is accessible via category/search and distinct from PM
    gk_search = gk.search_knowledge("Kepler")
    assert len(gk_search) == 1
    assert "Kepler's Laws" in gk_search[0].title
