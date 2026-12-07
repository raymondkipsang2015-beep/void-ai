"""Tests for conversation management, storage, search, and pagination."""

from __future__ import annotations

from pathlib import Path
import pytest

from void_ai.conversations.history import ConversationHistory
from void_ai.conversations.manager import ConversationManager
from void_ai.database.connection import DatabaseConnection
from void_ai.database.initialization import initialize_database


@pytest.fixture
def conv_mgr(tmp_path: Path) -> ConversationManager:
    db = initialize_database(tmp_path / "conv_test.db")
    return ConversationManager(db)


def test_create_and_retrieve_conversation(conv_mgr: ConversationManager) -> None:
    conv = conv_mgr.start_conversation(title="Test Architecture Chat", provider="gemini", model="gemini-1.5-flash")
    assert conv.id is not None
    assert conv.title == "Test Architecture Chat"

    retrieved = conv_mgr.get_conversation(conv.id)
    assert retrieved is not None
    assert retrieved.id == conv.id
    assert retrieved.title == "Test Architecture Chat"


def test_rename_and_search_conversation(conv_mgr: ConversationManager) -> None:
    conv = conv_mgr.start_conversation(title="Initial Title")
    conv_mgr.rename_conversation(conv.id, "Renamed Knowledge Discussion")

    search_results = conv_mgr.search_conversations("Knowledge")
    assert len(search_results) == 1
    assert search_results[0].id == conv.id
    assert search_results[0].title == "Renamed Knowledge Discussion"


def test_message_storage_and_ordering(conv_mgr: ConversationManager) -> None:
    conv = conv_mgr.start_conversation()

    m1 = conv_mgr.add_user_message(conv.id, "First message from user")
    m2 = conv_mgr.add_assistant_message(conv.id, "Response from VOID AI", provider="gemini", model="gemini-1.5-flash")

    messages = conv_mgr.get_messages(conv.id)
    assert len(messages) == 2
    assert messages[0].content == "First message from user"
    assert messages[0].role == "user"
    assert messages[1].content == "Response from VOID AI"
    assert messages[1].role == "assistant"


def test_prompt_context_budgeting(conv_mgr: ConversationManager) -> None:
    conv = conv_mgr.start_conversation()
    for i in range(10):
        conv_mgr.add_user_message(conv.id, f"Turn {i} question")
        conv_mgr.add_assistant_message(conv.id, f"Turn {i} answer")

    # Limit to 4 recent turns (4 messages)
    context = conv_mgr.get_prompt_context(conv.id, max_turns=4)
    assert len(context) == 4
    assert context[-1]["content"] == "Turn 9 answer"
