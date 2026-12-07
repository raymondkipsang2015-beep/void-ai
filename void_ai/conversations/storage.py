"""Persistent conversation and message storage abstraction."""

from __future__ import annotations

from typing import Any, List, Optional
from void_ai.database.connection import DatabaseConnection
from void_ai.database.models import ConversationRecord, MessageRecord
from void_ai.database.repositories import ConversationRepository, MessageRepository


class ConversationStorage:
    """Provides high-level persistent operations for conversations and message records."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.conversations = ConversationRepository(db)
        self.messages = MessageRepository(db)

    def create_conversation(
        self,
        title: str,
        provider: str,
        model: str,
        conversation_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ConversationRecord:
        return self.conversations.create(
            title=title,
            provider=provider,
            model=model,
            conversation_id=conversation_id,
            metadata=metadata,
        )

    def get_conversation(self, conversation_id: str) -> Optional[ConversationRecord]:
        return self.conversations.get(conversation_id)

    def list_conversations(self, limit: int = 50, offset: int = 0) -> list[ConversationRecord]:
        return self.conversations.list(limit=limit, offset=offset)

    def rename_conversation(self, conversation_id: str, new_title: str) -> bool:
        return self.conversations.update_title(conversation_id, new_title)

    def delete_conversation(self, conversation_id: str) -> bool:
        return self.conversations.delete(conversation_id)

    def search_conversations(self, query: str, limit: int = 20) -> list[ConversationRecord]:
        return self.conversations.search(query=query, limit=limit)

    def add_message(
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
        return self.messages.create(
            conversation_id=conversation_id,
            role=role,
            content=content,
            provider=provider,
            model=model,
            tokens_used=tokens_used,
            metadata=metadata,
            message_id=message_id,
        )

    def get_messages(
        self, conversation_id: str, limit: int = 100, offset: int = 0
    ) -> list[MessageRecord]:
        return self.messages.list_for_conversation(conversation_id, limit=limit, offset=offset)

    def get_recent_messages(
        self, conversation_id: str, limit: int = 100
    ) -> list[MessageRecord]:
        return self.messages.list_recent_for_conversation(conversation_id, limit=limit)

    def clear_messages(self, conversation_id: str) -> int:
        return self.messages.delete_for_conversation(conversation_id)
