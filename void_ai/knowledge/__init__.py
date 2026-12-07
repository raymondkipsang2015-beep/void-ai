"""General Knowledge Engine (Memory System B) for VOID AI.

Completely independent of Personal Memory (Memory System A).
"""

from void_ai.knowledge.interfaces import IKnowledgeBaseService
from void_ai.knowledge.knowledge_base import KnowledgeBaseService
from void_ai.knowledge.knowledge_database import KnowledgeDatabase, get_knowledge_db
from void_ai.knowledge.knowledge_exporter import KnowledgeExporter
from void_ai.knowledge.knowledge_manager import KnowledgeManager, get_knowledge_manager
from void_ai.knowledge.knowledge_models import (
    CANONICAL_CATEGORY_DEFINITIONS,
    CanonicalCategory,
    DuplicateMatchResult,
    DuplicateType,
    KnowledgeCategoryRecord,
    KnowledgeConflictRecord,
    KnowledgeHistoryRecord,
    KnowledgeRecord,
    KnowledgeRelationRecord,
    KnowledgeSearchResult,
    KnowledgeStats,
    RelationType,
    VerificationStatus,
)
from void_ai.knowledge.knowledge_processor import KnowledgeProcessor
from void_ai.knowledge.knowledge_retriever import KnowledgeRetriever
from void_ai.knowledge.knowledge_sync import KnowledgeSyncManager
from void_ai.knowledge.knowledge_validator import KnowledgeValidator

__all__ = [
    "IKnowledgeBaseService",
    "KnowledgeBaseService",
    "KnowledgeDatabase",
    "get_knowledge_db",
    "KnowledgeManager",
    "get_knowledge_manager",
    "KnowledgeProcessor",
    "KnowledgeRetriever",
    "KnowledgeValidator",
    "KnowledgeSyncManager",
    "KnowledgeExporter",
    "KnowledgeRecord",
    "KnowledgeCategoryRecord",
    "KnowledgeHistoryRecord",
    "KnowledgeConflictRecord",
    "KnowledgeRelationRecord",
    "KnowledgeSearchResult",
    "KnowledgeStats",
    "VerificationStatus",
    "CanonicalCategory",
    "RelationType",
    "DuplicateType",
    "DuplicateMatchResult",
    "CANONICAL_CATEGORY_DEFINITIONS",
]
