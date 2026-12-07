"""Central VOID AI engine orchestrating conversation, context, providers, and storage."""

from __future__ import annotations

from typing import Any, Callable, Generator, Optional
from void_ai.config.settings import AppSettings, get_settings
from void_ai.conversations.manager import ConversationManager
from void_ai.core.context_manager import ContextManager
from void_ai.core.request_manager import CancellationToken, RequestManager
from void_ai.core.response_manager import ResponseManager
from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.database.models import ConversationRecord, MessageRecord
from void_ai.diagnostics.logging_config import get_logger
from void_ai.providers.base import AIChunkResponse, AIResponse, ProviderError
from void_ai.providers.provider_manager import ProviderManager, get_provider_manager
from void_ai.security.validation import InputValidator

logger = get_logger("core.engine")


class VoidEngine:
    """The central intelligence engine for VOID AI."""

    def __init__(
        self,
        settings: Optional[AppSettings] = None,
        db: Optional[DatabaseConnection] = None,
        provider_manager: Optional[ProviderManager] = None,
        conversation_manager: Optional[ConversationManager] = None,
        memory_manager: Optional[Any] = None,
        knowledge_manager: Optional[Any] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.db = db or get_connection(self.settings.database_path)
        self.provider_manager = provider_manager or ProviderManager(self.settings)
        self.conversation_manager = conversation_manager or ConversationManager(self.db)
        self.context_manager = ContextManager()
        self.request_manager = RequestManager()

        if memory_manager:
            self.memory_manager = memory_manager
        else:
            from void_ai.memory.memory_manager import get_memory_manager
            self.memory_manager = get_memory_manager()

        if knowledge_manager:
            self.knowledge_manager = knowledge_manager
        else:
            from void_ai.knowledge.knowledge_manager import get_knowledge_manager
            self.knowledge_manager = get_knowledge_manager()

    def create_conversation(
        self, title: str = "New Conversation"
    ) -> ConversationRecord:
        """Create a new persistent conversation."""
        provider = self.settings.active_provider
        model = self.settings.active_model
        return self.conversation_manager.start_conversation(
            title=title, provider=provider, model=model
        )

    def _get_memory_context(self, user_id: str, prompt: str) -> Optional[str]:
        """Query personal memory (System A) for relevant user preferences and context."""
        try:
            memories = self.memory_manager.retrieve_relevant_memories(user_id=user_id, query_text=prompt)
            if memories:
                return self.memory_manager.format_memory_context(memories)
        except Exception as e:
            logger.error(f"Error retrieving personal memory context: {e}")
        return None

    def _get_knowledge_context(self, prompt: str) -> Optional[str]:
        """Query general knowledge engine (System B) for relevant reusable facts, concepts, and citations."""
        try:
            results = self.knowledge_manager.retrieve_relevant_knowledge(query=prompt, limit=4)
            if results:
                return self.knowledge_manager.format_knowledge_context(results)
        except Exception as e:
            logger.error(f"Error retrieving general knowledge context: {e}")
        return None

    def _dispatch_memory_extraction(self, conversation_id: str, user_id: str, prompt: str) -> None:
        """Asynchronously trigger memory candidate extraction in the background."""
        try:
            from void_ai.background.task_manager import get_task_manager
            bg_mgr = get_task_manager()
            bg_mgr.submit_task(
                job_type="memory_extraction",
                target=self.memory_manager.process_message,
                args=(conversation_id, user_id, prompt),
            )
        except Exception:
            # Fallback to direct synchronous execution
            try:
                self.memory_manager.process_message(conversation_id, user_id, prompt)
            except Exception as ex:
                logger.error(f"Fallback memory extraction failed: {ex}")

    def send_message(
        self,
        conversation_id: str,
        prompt: str,
        cancellation_token: Optional[CancellationToken] = None,
        user_id: Optional[str] = None,
    ) -> MessageRecord:
        """Execute a non-streaming turn: saves user prompt, calls provider, persists response."""
        valid_prompt = InputValidator.validate_message_content(prompt)
        uid = user_id or self.memory_manager.policy.active_user_id

        # 1. Persist the user message first
        user_msg = self.conversation_manager.add_user_message(
            conversation_id=conversation_id, content=valid_prompt
        )

        active_provider = self.provider_manager.get_active_provider()
        target_model = self.settings.active_model

        # 2. Retrieve relevant personal memory context (System A) and general knowledge (System B)
        mem_context = self._get_memory_context(uid, valid_prompt)
        know_context = self._get_knowledge_context(valid_prompt)

        # 3. Build the context and AIRequest with dual-memory injection
        req = self.context_manager.prepare_request(
            conversation_manager=self.conversation_manager,
            conversation_id=conversation_id,
            user_prompt=valid_prompt,
            model=target_model,
            max_output_tokens=self.settings.max_output_tokens,
            max_turns=self.settings.max_history_turns,
            stream=False,
            memory_context=mem_context,
            knowledge_context=know_context,
        )

        # 4. Execute with retries and fallback
        def _execute() -> AIResponse:
            return self.provider_manager.execute_with_fallback(req)

        try:
            response = self.request_manager.execute_with_retry(
                _execute, cancellation_token=cancellation_token
            )
        except Exception as e:
            logger.error(f"Engine failed to generate response: {e}")
            raise

        # 5. Persist the assistant message
        assistant_msg = self.conversation_manager.add_assistant_message(
            conversation_id=conversation_id,
            content=response.content,
            provider=response.provider,
            model=response.model,
            tokens_used=response.tokens_used,
            metadata=response.metadata,
        )

        # 6. Extract personal memory asynchronously
        self._dispatch_memory_extraction(conversation_id, uid, valid_prompt)

        logger.info(
            f"Successfully processed turn in conversation {conversation_id} via {response.provider}"
        )
        return assistant_msg

    def stream_message(
        self,
        conversation_id: str,
        prompt: str,
        chunk_callback: Optional[Callable[[str], None]] = None,
        cancellation_token: Optional[CancellationToken] = None,
        user_id: Optional[str] = None,
    ) -> MessageRecord:
        """Stream response chunks in real-time and persist the assembled message."""
        valid_prompt = InputValidator.validate_message_content(prompt)
        uid = user_id or self.memory_manager.policy.active_user_id

        # 1. Persist user message
        user_msg = self.conversation_manager.add_user_message(
            conversation_id=conversation_id, content=valid_prompt
        )

        active_provider = self.provider_manager.get_active_provider()
        target_model = self.settings.active_model

        # 2. Retrieve relevant personal memory context (System A) and general knowledge (System B)
        mem_context = self._get_memory_context(uid, valid_prompt)
        know_context = self._get_knowledge_context(valid_prompt)

        # 3. Prepare request with dual-memory context
        req = self.context_manager.prepare_request(
            conversation_manager=self.conversation_manager,
            conversation_id=conversation_id,
            user_prompt=valid_prompt,
            model=target_model,
            max_output_tokens=self.settings.max_output_tokens,
            max_turns=self.settings.max_history_turns,
            stream=True,
            memory_context=mem_context,
            knowledge_context=know_context,
        )

        # 4. Stream from provider
        response_mgr = ResponseManager()
        try:
            for chunk in self.provider_manager.stream_with_fallback(req):
                if cancellation_token and cancellation_token.is_cancelled:
                    logger.info("Streaming interrupted by user cancellation.")
                    break

                delta = response_mgr.append_chunk(chunk)
                if delta and chunk_callback:
                    chunk_callback(delta)

            final_response = response_mgr.build_final_response(
                provider=active_provider.name, model=target_model
            )

            # Persist assistant message
            assistant_msg = self.conversation_manager.add_assistant_message(
                conversation_id=conversation_id,
                content=final_response.content,
                provider=final_response.provider,
                model=final_response.model,
                tokens_used=final_response.tokens_used,
                metadata=final_response.metadata,
            )

            # 5. Extract personal memory asynchronously
            self._dispatch_memory_extraction(conversation_id, uid, valid_prompt)

            return assistant_msg

        except Exception as e:
            logger.error(f"Engine streaming error: {e}")
            raise

    def search_offline_knowledge(self, query: str, limit: int = 5) -> list[Any]:
        """Directly query the local General Knowledge Database without any external AI provider."""
        return self.knowledge_manager.retrieve_relevant_knowledge(query=query, limit=limit)

    def answer_offline(self, query: str) -> str:
        """Provide a factual offline answer from local knowledge when AI providers or internet are unavailable."""
        results = self.search_offline_knowledge(query=query, limit=3)
        if not results:
            return (
                "No matching records found in the local VOID General Knowledge Engine, "
                "and no external AI provider or internet connection is currently available."
            )

        lines = ["Information retrieved directly from local VOID General Knowledge Engine:\n"]
        for res in results:
            rec = res.record
            status_tag = f"[{rec.verification_status.value.upper()}]"
            lines.append(f"{status_tag} {rec.title} ({rec.category})")
            lines.append(f"{rec.content}")
            lines.append(f"Source: {rec.source} | Confidence: {rec.confidence:.2f}\n")

        return "\n".join(lines).strip()


_GLOBAL_ENGINE: Optional[VoidEngine] = None


def get_engine() -> VoidEngine:
    global _GLOBAL_ENGINE
    if _GLOBAL_ENGINE is None:
        _GLOBAL_ENGINE = VoidEngine()
    return _GLOBAL_ENGINE
