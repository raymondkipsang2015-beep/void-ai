"""Central orchestrator for the VOID Personal Memory Engine."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, List, Optional
from uuid import uuid4

from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.diagnostics.logging_config import get_logger
from void_ai.memory.memory_backup import MemoryBackupService
from void_ai.memory.memory_deduplicator import DuplicateAction, MemoryDeduplicator
from void_ai.memory.memory_exporter import MemoryExporter
from void_ai.memory.memory_extractor import MemoryExtractor
from void_ai.memory.memory_models import (
    CaptureMode,
    ExtractedMemoryCandidate,
    MemoryCategory,
    MemoryHistoryItem,
    MemoryImportance,
    MemoryStats,
    MemoryStatus,
    PersonalMemoryItem,
    PrivacyLevel,
)
from void_ai.memory.memory_policy import MemoryPolicy, get_memory_policy, save_memory_policy
from void_ai.memory.memory_repository import MemoryRepository
from void_ai.memory.memory_retriever import MemoryRetriever
from void_ai.security.permissions import Permission, permissions

logger = get_logger("memory.manager")


class MemoryManager:
    """The VOID Personal Memory Engine managing extraction, deduplication, recall, and retention."""

    def __init__(
        self,
        db: Optional[DatabaseConnection] = None,
        policy: Optional[MemoryPolicy] = None,
    ) -> None:
        self.db = db or get_connection()
        self.repo = MemoryRepository(self.db)
        self.policy = policy or get_memory_policy()
        self.retriever = MemoryRetriever(self.repo)
        self.backup_service = MemoryBackupService(self.repo)

    def process_message(
        self,
        conversation_id: str,
        user_id: str,
        message_text: str,
    ) -> list[PersonalMemoryItem]:
        """Analyze message text, extract candidate memories, apply deduplication, and persist."""
        if not self.policy.enabled or self.policy.capture_mode == CaptureMode.DISABLED:
            logger.debug("Personal memory is disabled; skipping extraction.")
            return []

        if self.policy.capture_mode == CaptureMode.EXPLICIT_ONLY:
            # Only store if user explicitly prefixed with "remember:" or "save:"
            if not message_text.lower().startswith(("remember:", "save:")):
                return []

        candidates = MemoryExtractor.extract_candidates(message_text)
        if not candidates:
            return []

        existing_records = self.repo.list_records(user_id=user_id, status=MemoryStatus.ACTIVE, limit=500)
        saved_items: list[PersonalMemoryItem] = []

        for cand in candidates:
            # Skip negative intent or sensitive credentials
            if cand.is_negative_intent:
                logger.info("Skipping memory creation due to explicit negative user intent.")
                continue
            if cand.is_sensitive and self.policy.sensitive_filter_enabled:
                logger.warning("Blocked storage of sensitive credential or token.")
                continue
            if cand.category.value in self.policy.excluded_categories:
                logger.debug(f"Category {cand.category.value} is excluded by policy.")
                continue

            # Evaluate duplicates / updates
            action, matched_item = MemoryDeduplicator.evaluate(cand, existing_records)

            if action == DuplicateAction.EXACT_DUPLICATE:
                logger.debug(f"Ignored exact duplicate memory for user '{user_id}'")
                continue

            elif action == DuplicateAction.PROJECT_EXCEPTION:
                # Store as a scoped project decision without overwriting general preference
                now = datetime.utcnow().isoformat()
                item = PersonalMemoryItem(
                    id=f"pm_{uuid4().hex[:14]}",
                    user_id=user_id,
                    category=MemoryCategory.PROJECT_DECISIONS,
                    title=cand.title,
                    content=cand.content,
                    importance=MemoryImportance.HIGH,
                    confidence=cand.confidence,
                    status=MemoryStatus.ACTIVE,
                    source="conversation",
                    source_id=conversation_id,
                    created_at=now,
                    updated_at=now,
                    metadata={"project_scope": cand.project_scope},
                )
                self.repo.save(item)
                saved_items.append(item)
                logger.info(f"Recorded project-scoped decision '{item.title}'")

            elif action == DuplicateAction.CORRECTION and matched_item:
                # Update existing memory and archive previous version in history
                matched_item.content = cand.content
                matched_item.confidence = cand.confidence
                if cand.importance != MemoryImportance.NORMAL:
                    matched_item.importance = cand.importance
                updated = self.repo.update_record(
                    matched_item,
                    change_reason="User correction during conversation",
                    modified_by=user_id,
                )
                saved_items.append(updated)
                logger.info(f"Updated memory {updated.id} with version {updated.version} (Correction)")

            elif action == DuplicateAction.ADDITION and matched_item:
                # Augment existing memory
                if cand.content not in matched_item.content:
                    matched_item.content = f"{matched_item.content}; {cand.content}"
                    updated = self.repo.update_record(
                        matched_item,
                        change_reason="Additional details added",
                        modified_by=user_id,
                    )
                    saved_items.append(updated)
                    logger.info(f"Augmented memory {updated.id}")

            else:
                # Distinct new memory
                status = (
                    MemoryStatus.PENDING_APPROVAL
                    if self.policy.capture_mode == CaptureMode.REQUIRE_APPROVAL
                    else MemoryStatus.ACTIVE
                )
                now = datetime.utcnow().isoformat()
                expires = None
                if cand.is_temporary:
                    expires = (datetime.utcnow() + timedelta(days=self.policy.temporary_retention_days)).isoformat()

                item = PersonalMemoryItem(
                    id=f"pm_{uuid4().hex[:14]}",
                    user_id=user_id,
                    category=cand.category,
                    title=cand.title,
                    content=cand.content,
                    importance=cand.importance,
                    confidence=cand.confidence,
                    status=status,
                    source="conversation",
                    source_id=conversation_id,
                    created_at=now,
                    updated_at=now,
                    expires_at=expires,
                )
                self.repo.save(item)
                saved_items.append(item)
                logger.info(f"Saved new personal memory '{item.title}' [{item.category.value}] for user '{user_id}'")

        return saved_items

    def retrieve_relevant_memories(
        self,
        user_id: str,
        query_text: str,
        limit: Optional[int] = None,
    ) -> list[PersonalMemoryItem]:
        """Query personal memories relevant to user_text."""
        if not self.policy.enabled:
            return []
        max_limit = limit or self.policy.max_retrieval_items
        return self.retriever.retrieve_relevant(
            user_id=user_id,
            query=query_text,
            limit=max_limit,
            min_threshold=self.policy.min_relevance_threshold,
        )

    def format_memory_context(self, memories: list[PersonalMemoryItem]) -> str:
        """Format memories into a structured context block for injection into AI prompts."""
        return MemoryRetriever.format_context_block(memories)

    def create_memory(
        self,
        user_id: str,
        category: MemoryCategory,
        title: str,
        content: str,
        importance: MemoryImportance = MemoryImportance.NORMAL,
        confidence: float = 1.0,
        privacy_level: PrivacyLevel = PrivacyLevel.STANDARD,
        source: str = "user_explicit",
        expires_at: Optional[str] = None,
    ) -> PersonalMemoryItem:
        """Manually create an explicit personal memory."""
        now = datetime.utcnow().isoformat()
        item = PersonalMemoryItem(
            id=f"pm_{uuid4().hex[:14]}",
            user_id=user_id,
            category=category,
            title=title.strip(),
            content=content.strip(),
            importance=importance,
            confidence=confidence,
            privacy_level=privacy_level,
            status=MemoryStatus.ACTIVE,
            source=source,
            created_at=now,
            updated_at=now,
            expires_at=expires_at,
        )
        return self.repo.save(item)

    def update_memory(
        self,
        memory_id: str,
        user_id: str,
        title: str,
        content: str,
        category: Optional[MemoryCategory] = None,
        importance: Optional[MemoryImportance] = None,
        change_reason: str = "User manual edit",
    ) -> Optional[PersonalMemoryItem]:
        """Update an existing memory with version history."""
        existing = self.repo.get(memory_id, user_id)
        if not existing:
            return None
        existing.title = title.strip()
        existing.content = content.strip()
        if category:
            existing.category = category
        if importance:
            existing.importance = importance
        return self.repo.update_record(existing, change_reason=change_reason, modified_by=user_id)

    def delete_memory(self, memory_id: str, user_id: str, permanent: bool = False) -> bool:
        """Delete memory (soft deletion by default, permanent if requested)."""
        return self.repo.delete_record(memory_id, user_id, soft=not permanent)

    def archive_memory(self, memory_id: str, user_id: str) -> bool:
        return self.repo.archive_record(memory_id, user_id)

    def restore_memory(self, memory_id: str, user_id: str) -> bool:
        return self.repo.restore_record(memory_id, user_id)

    def get_memory_history(self, memory_id: str) -> list[MemoryHistoryItem]:
        return self.repo.list_history(memory_id)

    def get_dashboard_stats(self, user_id: str) -> MemoryStats:
        return self.repo.get_stats(user_id)

    def cleanup_expired(self, user_id: str) -> int:
        return self.repo.delete_expired_records(user_id)

    def export_memories(
        self, user_id: str, format_type: str = "json", dest_path: Optional[Path | str] = None
    ) -> Path:
        memories = self.repo.list_records(user_id=user_id, limit=50000)
        from void_ai.config.environment import find_project_root
        root = find_project_root()
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")

        if format_type.lower() == "csv":
            target = dest_path or root / "data" / f"personal_memory_{user_id}_{timestamp}.csv"
            return MemoryExporter.export_csv(memories, target)
        else:
            target = dest_path or root / "data" / f"personal_memory_{user_id}_{timestamp}.json"
            return MemoryExporter.export_json(memories, target)

    def backup(self, user_id: str, dest_path: Optional[Path | str] = None) -> Path:
        return self.backup_service.create_backup(user_id, dest_path)

    def restore(self, backup_file: Path | str, target_user_id: Optional[str] = None) -> dict[str, Any]:
        return self.backup_service.restore_backup(backup_file, target_user_id)


_GLOBAL_MEMORY_MANAGER: Optional[MemoryManager] = None


def get_memory_manager() -> MemoryManager:
    global _GLOBAL_MEMORY_MANAGER
    if _GLOBAL_MEMORY_MANAGER is None:
        _GLOBAL_MEMORY_MANAGER = MemoryManager()
    return _GLOBAL_MEMORY_MANAGER
