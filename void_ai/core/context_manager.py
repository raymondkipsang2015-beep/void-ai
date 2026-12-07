"""Context window management, system prompt assembly, and token budgeting."""

from __future__ import annotations

from typing import List, Optional
from void_ai.conversations.manager import ConversationManager
from void_ai.database.models import MessageRecord
from void_ai.providers.base import AIRequest

DEFAULT_SYSTEM_PROMPT = (
    "You are VOID AI, an independent desktop artificial intelligence assistant. "
    "Provide accurate, direct, reasoned, and helpful answers. "
    "Adhere to factual correctness and state limitations when uncertain."
)


class ContextManager:
    """Prepares and bounds conversational context for AI model invocation."""

    def __init__(self, system_prompt: str = DEFAULT_SYSTEM_PROMPT) -> None:
        self.system_prompt = system_prompt

    def prepare_request(
        self,
        conversation_manager: ConversationManager,
        conversation_id: str,
        user_prompt: str,
        model: str,
        max_output_tokens: int = 4096,
        max_turns: int = 30,
        stream: bool = False,
        memory_context: Optional[str] = None,
        knowledge_context: Optional[str] = None,
    ) -> AIRequest:
        """Assemble the complete AIRequest from conversation history, personal memory, general knowledge, and user prompt."""
        # Retrieve recent history turns
        history = conversation_manager.get_prompt_context(
            conversation_id=conversation_id, max_turns=max_turns
        )

        system_sections = [self.system_prompt]
        if memory_context and memory_context.strip():
            system_sections.append(memory_context.strip())
        if knowledge_context and knowledge_context.strip():
            system_sections.append(knowledge_context.strip())

        full_system_prompt = "\n\n".join(system_sections)

        messages: list[dict[str, str]] = []
        if full_system_prompt:
            messages.append({"role": "system", "content": full_system_prompt})

        messages.extend(history)
        messages.append({"role": "user", "content": user_prompt})

        return AIRequest(
            messages=messages,
            model=model,
            max_tokens=max_output_tokens,
            stream=stream,
            system_instruction=full_system_prompt,
            metadata={"conversation_id": conversation_id},
        )
