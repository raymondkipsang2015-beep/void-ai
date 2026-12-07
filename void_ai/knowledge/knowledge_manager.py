"""Central facade coordinator for VOID General Knowledge Engine (Memory System B).

Orchestrates database persistence, parsing/extraction, intelligent retrieval,
validation, dispute handling, and exports.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, List, Optional, Tuple

from void_ai.config.settings import get_settings
from void_ai.diagnostics.logging_config import get_logger
from void_ai.knowledge.knowledge_database import KnowledgeDatabase, get_knowledge_db
from void_ai.knowledge.knowledge_exporter import KnowledgeExporter
from void_ai.knowledge.knowledge_models import (
    DuplicateMatchResult,
    DuplicateType,
    KnowledgeCategoryRecord,
    KnowledgeConflictRecord,
    KnowledgeHistoryRecord,
    KnowledgeRecord,
    KnowledgeSearchResult,
    KnowledgeStats,
    VerificationStatus,
)
from void_ai.knowledge.knowledge_processor import KnowledgeProcessor
from void_ai.knowledge.knowledge_retriever import KnowledgeRetriever
from void_ai.knowledge.knowledge_sync import KnowledgeSyncManager
from void_ai.knowledge.knowledge_validator import KnowledgeValidator
from void_ai.security.permissions import Permission, permissions

logger = get_logger("knowledge.manager")


class KnowledgeManager:
    """High-level service interface for the independent General Knowledge Engine."""

    def __init__(self, db: Optional[KnowledgeDatabase] = None) -> None:
        self.db = db or get_knowledge_db()
        self.processor = KnowledgeProcessor(self.db)
        self.validator = KnowledgeValidator(self.db)
        self.retriever = KnowledgeRetriever(self.db)
        self.sync = KnowledgeSyncManager(self.db, self.validator)
        self.exporter = KnowledgeExporter(self.db)

    # -------------------------------------------------------------------------
    # KNOWLEDGE INGESTION & CREATION
    # -------------------------------------------------------------------------

    def add_knowledge(
        self,
        title: str,
        content: str,
        subject: str,
        category: Optional[str] = None,
        subcategory: str = "",
        source: str = "curated",
        source_url: str = "",
        keywords: Optional[list[str]] = None,
        verified: bool = False,
        confidence: float = 0.8,
        importance: int = 3,
        allow_duplicate: bool = False,
        metadata: Optional[dict[str, Any]] = None,
    ) -> KnowledgeRecord:
        """Add a general knowledge entry after validation and duplicate checks."""
        permissions.require(Permission.WRITE_GENERAL_KNOWLEDGE)

        # 1. Content and safety checks
        self.processor.validate_content(title, content)

        # 2. Duplicate detection
        dup_result = self.processor.check_duplicate(title=title, content=content, subject=subject)
        if not allow_duplicate and dup_result.match_type == DuplicateType.EXACT_MATCH:
            raise ValueError(
                f"Duplicate knowledge rejected: exact match already exists with ID '{dup_result.existing_record.id}' ('{dup_result.existing_record.title}')"
            )

        # 3. Category inference if missing
        final_category = category.strip().lower() if category and category.strip() else self.processor.infer_category(subject, title, content)
        final_keywords = keywords if keywords is not None else self.processor.extract_keywords(title, content)

        status = VerificationStatus.VERIFIED if verified else VerificationStatus.UNVERIFIED

        record = KnowledgeRecord(
            id="",
            title=title.strip(),
            content=content.strip(),
            subject=subject.strip(),
            category=final_category,
            subcategory=subcategory.strip(),
            keywords=final_keywords,
            source=source.strip(),
            source_url=source_url.strip(),
            verification_status=status,
            confidence=max(0.0, min(1.0, confidence)),
            importance=max(1, min(5, importance)),
            version=1,
            metadata=metadata or {},
        )

        saved = self.db.save_record(record)

        # Automatically link conceptually related existing knowledge
        self.sync.auto_link_related(saved)

        logger.info(f"Knowledge record '{saved.title}' successfully created [ID: {saved.id}, Status: {status.value}]")
        return saved

    def import_text_document(
        self,
        text_content: str,
        source: str = "document_import",
        source_url: str = "",
        default_subject: str = "General",
        default_category: Optional[str] = None,
    ) -> list[KnowledgeRecord]:
        """Parse, validate, and import multiple factual records from a text document."""
        candidates = self.processor.process_incoming_text(
            raw_text=text_content,
            source=source,
            source_url=source_url,
            default_subject=default_subject,
            default_category=default_category,
        )

        imported: list[KnowledgeRecord] = []
        for cand in candidates:
            try:
                rec = self.add_knowledge(
                    title=cand.title,
                    content=cand.content,
                    subject=cand.subject,
                    category=cand.category,
                    source=cand.source,
                    source_url=cand.source_url,
                    keywords=cand.keywords,
                    verified=False,  # Imported records always start UNVERIFIED
                    confidence=cand.confidence,
                    importance=cand.importance,
                )
                imported.append(rec)
            except Exception as e:
                logger.warning(f"Skipped candidate during import ('{cand.title}'): {e}")

        logger.info(f"Imported {len(imported)} / {len(candidates)} records from document")
        return imported

    # -------------------------------------------------------------------------
    # RETRIEVAL & CONTEXT GENERATION
    # -------------------------------------------------------------------------

    def retrieve_relevant_knowledge(
        self,
        query: str,
        category: Optional[str] = None,
        subject: Optional[str] = None,
        verification_status: Optional[str] = None,
        limit: int = 5,
        include_related: bool = True,
    ) -> list[KnowledgeSearchResult]:
        """Search and rank knowledge entries relevant to user query."""
        return self.retriever.search(
            query=query,
            category=category,
            subject=subject,
            verification_status=verification_status,
            limit=limit,
            include_related=include_related,
        )

    def format_knowledge_context(self, search_results: list[KnowledgeSearchResult]) -> str:
        """Format retrieved records into a prompt context block for AI providers."""
        return self.retriever.format_knowledge_context(search_results)

    # -------------------------------------------------------------------------
    # RECORD OPERATIONS & LIFECYCLE
    # -------------------------------------------------------------------------

    def get_record(self, record_id: str) -> Optional[KnowledgeRecord]:
        """Fetch record by ID."""
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)
        return self.db.get_record(record_id)

    def update_record(
        self,
        record: KnowledgeRecord,
        change_summary: str = "Updated",
        changed_by: str = "user",
    ) -> KnowledgeRecord:
        """Update record with full version tracking."""
        permissions.require(Permission.WRITE_GENERAL_KNOWLEDGE)
        self.processor.validate_content(record.title, record.content)
        return self.db.update_record(record, change_summary=change_summary, changed_by=changed_by)

    def delete_record(self, record_id: str, hard_delete: bool = False) -> bool:
        """Delete or archive knowledge record."""
        permissions.require(Permission.WRITE_GENERAL_KNOWLEDGE)
        return self.db.delete_record(record_id, hard_delete=hard_delete)

    def list_records(
        self,
        category: Optional[str] = None,
        verification_status: Optional[str] = None,
        subject: Optional[str] = None,
        is_active: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[KnowledgeRecord], int]:
        """List records with pagination and filters."""
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)
        return self.db.list_records(
            category=category,
            verification_status=verification_status,
            subject=subject,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )

    # -------------------------------------------------------------------------
    # VERIFICATION & DISPUTES
    # -------------------------------------------------------------------------

    def verify_record(
        self,
        record_id: str,
        confidence: float = 0.95,
        notes: str = "Verified by human review",
        verifier: str = "user",
    ) -> KnowledgeRecord:
        """Approve and mark a record as VERIFIED."""
        return self.validator.verify_record(
            record_id=record_id, confidence=confidence, notes=notes, verifier=verifier
        )

    def dispute_record(
        self,
        record_id: str,
        conflicting_claim: str,
        source_a: str,
        source_b: str,
        notes: str = "",
    ) -> KnowledgeConflictRecord:
        """Mark record as DISPUTED and log conflict."""
        return self.validator.dispute_record(
            record_id=record_id,
            conflicting_claim=conflicting_claim,
            source_a=source_a,
            source_b=source_b,
            notes=notes,
        )

    def mark_outdated(self, record_id: str, superseding_id: Optional[str] = None) -> KnowledgeRecord:
        """Mark record as OUTDATED."""
        return self.validator.mark_outdated(record_id, superseding_id=superseding_id)

    def reject_record(self, record_id: str, reason: str = "Failed validation") -> KnowledgeRecord:
        """Mark record as REJECTED."""
        return self.validator.reject_record(record_id, reason=reason)

    def get_history(self, record_id: str) -> list[KnowledgeHistoryRecord]:
        """Fetch version history."""
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)
        return self.db.get_history_for_record(record_id)

    def get_conflicts(self, record_id: str) -> list[KnowledgeConflictRecord]:
        """Fetch conflicts on a record."""
        permissions.require(Permission.READ_GENERAL_KNOWLEDGE)
        return self.db.get_conflicts_for_record(record_id)

    def resolve_conflict(self, conflict_id: str, notes: str = "") -> bool:
        """Resolve a recorded conflict."""
        permissions.require(Permission.WRITE_GENERAL_KNOWLEDGE)
        return self.db.resolve_conflict(conflict_id, notes=notes)

    # -------------------------------------------------------------------------
    # CATEGORIES & STATS
    # -------------------------------------------------------------------------

    def list_categories(self) -> list[KnowledgeCategoryRecord]:
        """List knowledge categories."""
        return self.db.list_categories()

    def add_category(
        self,
        name: str,
        slug: str,
        description: str = "",
        parent_id: Optional[str] = None,
    ) -> KnowledgeCategoryRecord:
        """Add a custom category."""
        permissions.require(Permission.WRITE_GENERAL_KNOWLEDGE)
        return self.db.add_category(name, slug, description, parent_id, is_canonical=False)

    def get_stats(self) -> KnowledgeStats:
        """Get subsystem metrics."""
        return self.db.get_stats()

    # -------------------------------------------------------------------------
    # EXPORT & BACKUP
    # -------------------------------------------------------------------------

    def export_json(self, output_path: Optional[Path] = None) -> Path:
        """Export to JSON."""
        return self.exporter.export_to_json(output_path)

    def export_csv(self, output_path: Optional[Path] = None) -> Path:
        """Export to CSV."""
        return self.exporter.export_to_csv(output_path)

    def backup_database(self, backup_dir: Optional[Path] = None) -> Path:
        """Create SQLite backup."""
        return self.exporter.create_database_backup(backup_dir)

    def restore_database(self, backup_file: Path) -> bool:
        """Restore database from backup."""
        return self.exporter.restore_database_backup(backup_file)


_GLOBAL_KNOWLEDGE_MANAGER: Optional[KnowledgeManager] = None


def get_knowledge_manager(db_path: Optional[Path] = None) -> KnowledgeManager:
    """Singleton getter for KnowledgeManager."""
    global _GLOBAL_KNOWLEDGE_MANAGER
    if db_path is not None:
        db = get_knowledge_db(db_path)
        return KnowledgeManager(db)
    if _GLOBAL_KNOWLEDGE_MANAGER is None:
        _GLOBAL_KNOWLEDGE_MANAGER = KnowledgeManager()
    return _GLOBAL_KNOWLEDGE_MANAGER
