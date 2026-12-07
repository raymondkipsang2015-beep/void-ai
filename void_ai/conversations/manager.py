"""High-level conversation manager coordinating storage, history, and message flows."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from void_ai.conversations.history import ConversationHistory
from void_ai.conversations.storage import ConversationStorage
from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.database.models import ConversationRecord, MessageRecord
from void_ai.diagnostics.logging_config import get_logger

logger = get_logger("conversations.manager")


class ConversationManager:
    """Orchestrates conversations, active states, and context generation."""

    def __init__(self, db: Optional[DatabaseConnection] = None) -> None:
        self.db = db or get_connection()
        self.storage = ConversationStorage(self.db)
        self._active_conversation_id: Optional[str] = None

    @property
    def active_conversation_id(self) -> Optional[str]:
        return self._active_conversation_id

    def set_active_conversation(self, conversation_id: Optional[str]) -> None:
        self._active_conversation_id = conversation_id

    def start_conversation(
        self,
        title: str = "New Conversation",
        provider: str = "gemini",
        model: str = "gemini-1.5-flash",
    ) -> ConversationRecord:
        """Create a new persistent conversation and set it as active."""
        conv = self.storage.create_conversation(title=title, provider=provider, model=model)
        self._active_conversation_id = conv.id
        logger.info(f"Started new conversation {conv.id} titled '{conv.title}'")
        return conv

    def get_conversation(self, conversation_id: str) -> Optional[ConversationRecord]:
        return self.storage.get_conversation(conversation_id)

    def list_conversations(self, limit: int = 50, offset: int = 0) -> list[ConversationRecord]:
        return self.storage.list_conversations(limit=limit, offset=offset)

    def rename_conversation(self, conversation_id: str, new_title: str) -> bool:
        return self.storage.rename_conversation(conversation_id, new_title)

    def delete_conversation(self, conversation_id: str) -> bool:
        if self._active_conversation_id == conversation_id:
            self._active_conversation_id = None
        return self.storage.delete_conversation(conversation_id)

    def search_conversations(self, query: str, limit: int = 20) -> list[ConversationRecord]:
        return self.storage.search_conversations(query=query, limit=limit)

    def add_user_message(self, conversation_id: str, content: str) -> MessageRecord:
        """Persist a user message."""
        return self.storage.add_message(
            conversation_id=conversation_id,
            role="user",
            content=content,
        )

    def add_assistant_message(
        self,
        conversation_id: str,
        content: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        tokens_used: Optional[int] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> MessageRecord:
        """Persist an assistant message."""
        return self.storage.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=content,
            provider=provider,
            model=model,
            tokens_used=tokens_used,
            metadata=metadata,
        )

    def get_messages(
        self, conversation_id: str, limit: int = 100, offset: int = 0
    ) -> list[MessageRecord]:
        return self.storage.get_messages(conversation_id, limit=limit, offset=offset)

    def clear_conversation(self, conversation_id: str) -> int:
        return self.storage.clear_messages(conversation_id)

    def get_prompt_context(
        self, conversation_id: str, max_turns: int = 30
    ) -> list[dict[str, str]]:
        """Retrieve recent formatted message history for prompt dispatch."""
        messages = self.storage.get_recent_messages(conversation_id, limit=max_turns)
        return ConversationHistory.format_for_prompt(messages, max_turns=max_turns)
