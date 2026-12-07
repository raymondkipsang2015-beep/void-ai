"""Conversation history formatting, pagination, and context window trimming."""

from __future__ import annotations

from typing import List
from void_ai.database.models import MessageRecord


class ConversationHistory:
    """Manages history formatting and window budgeting for prompt generation."""

    @staticmethod
    def format_for_prompt(
        messages: list[MessageRecord], max_turns: int = 30
    ) -> list[dict[str, str]]:
        """Convert MessageRecords into standard role/content dicts for AI providers."""
        # Keep most recent messages up to max_turns
        if len(messages) > max_turns:
            trimmed = messages[-max_turns:]
        else:
            trimmed = messages

        formatted: list[dict[str, str]] = []
        for msg in trimmed:
            # Map roles: standard "user", "assistant", "system"
            role = msg.role.lower()
            if role not in ("user", "assistant", "system"):
                role = "user"
            formatted.append({"role": role, "content": msg.content})

        return formatted

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Heuristic token estimation (~4 characters per token)."""
        if not text:
            return 0
        return max(1, len(text) // 4)
