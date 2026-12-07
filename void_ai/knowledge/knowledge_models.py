"""Data models and enums for VOID General Knowledge Engine (Memory System B).

Strictly independent of Personal Memory (Memory System A).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, List, Optional


class VerificationStatus(str, Enum):
    """Knowledge validation and credibility workflow states."""
    PENDING = "pending"
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    DISPUTED = "disputed"
    OUTDATED = "outdated"
    REJECTED = "rejected"


class CanonicalCategory(str, Enum):
    """Initial canonical knowledge taxonomy for VOID AI."""
    SCIENCE = "science"
    MATHEMATICS = "mathematics"
    PHYSICS = "physics"
    CHEMISTRY = "chemistry"
    BIOLOGY = "biology"
    COMPUTER_SCIENCE = "computer_science"
    PROGRAMMING = "programming"
    ARTIFICIAL_INTELLIGENCE = "artificial_intelligence"
    ENGINEERING = "engineering"
    TECHNOLOGY = "technology"
    HISTORY = "history"
    GEOGRAPHY = "geography"
    EDUCATION = "education"
    LANGUAGE = "language"
    GENERAL_KNOWLEDGE = "general_knowledge"


CANONICAL_CATEGORY_DEFINITIONS = [
    ("science", "Science", "Empirical study of the physical and natural world.", None),
    ("mathematics", "Mathematics", "Study of numbers, quantities, space, structure, and patterns.", None),
    ("physics", "Physics", "Matter, fundamental forces, energy, motion, and space-time.", "science"),
    ("chemistry", "Chemistry", "Composition, properties, structures, and reactions of substances.", "science"),
    ("biology", "Biology", "Living organisms, genetics, cellular structures, and ecosystems.", "science"),
    ("computer_science", "Computer Science", "Computation, theory, data structures, algorithms, and systems.", None),
    ("programming", "Programming", "Software languages, paradigms, development patterns, and architectures.", "computer_science"),
    ("artificial_intelligence", "Artificial Intelligence", "Machine learning, neural networks, NLP, and intelligent agents.", "computer_science"),
    ("engineering", "Engineering", "Design, construction, machinery, systems, and practical structures.", None),
    ("technology", "Technology", "Digital systems, devices, hardware, networks, and technical tools.", None),
    ("history", "History", "Recorded human past, civilizations, eras, and major events.", None),
    ("geography", "Geography", "Earth surface, continents, climate, physical features, and countries.", None),
    ("education", "Education", "Pedagogy, learning methodologies, educational foundations, and curricula.", None),
    ("language", "Language", "Linguistics, grammar, semantics, etymology, and translation.", None),
    ("general_knowledge", "General Knowledge", "Broad factual references, trivia, encyclopedic entries, and general topics.", None),
]


class RelationType(str, Enum):
    """Semantic relation types between knowledge concepts."""
    RELATED_TO = "related_to"
    IS_A = "is_a"
    PART_OF = "part_of"
    PREREQUISITE = "prerequisite"
    CONTRASTS_WITH = "contrasts_with"
    APPLICATION_OF = "application_of"


class DuplicateType(str, Enum):
    """Classification of similarity against existing knowledge."""
    EXACT_MATCH = "exact_match"
    SIMILAR_TITLE = "similar_title"
    OVERLAPPING_CONTENT = "overlapping_content"
    DISTINCT = "distinct"


@dataclass
class KnowledgeRecord:
    """Core general knowledge record (System B, ID prefix: gk_)."""
    id: str
    title: str
    content: str
    subject: str
    category: str
    subcategory: str = ""
    keywords: list[str] = field(default_factory=list)
    source: str = "curated"
    source_url: str = ""
    created_at: str = ""
    updated_at: str = ""
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    confidence: float = 0.8
    importance: int = 3
    version: int = 1
    related_ids: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    is_active: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "subject": self.subject,
            "category": self.category,
            "subcategory": self.subcategory,
            "keywords": self.keywords,
            "source": self.source,
            "source_url": self.source_url,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "verification_status": (
                self.verification_status.value
                if hasattr(self.verification_status, "value")
                else str(self.verification_status)
            ),
            "confidence": self.confidence,
            "importance": self.importance,
            "version": self.version,
            "related_ids": self.related_ids,
            "metadata": self.metadata,
            "is_active": self.is_active,
        }


@dataclass
class KnowledgeCategoryRecord:
    """Knowledge taxonomy category."""
    id: str
    name: str
    slug: str
    description: str
    parent_id: Optional[str] = None
    is_canonical: bool = True
    created_at: str = ""


@dataclass
class KnowledgeHistoryRecord:
    """Immutable version history for audit trails and updates."""
    id: str
    record_id: str
    version: int
    title: str
    content: str
    subject: str
    category: str
    subcategory: str
    source: str
    source_url: str
    verification_status: str
    confidence: float
    change_summary: str
    changed_at: str
    changed_by: str = "system"


@dataclass
class KnowledgeConflictRecord:
    """Explicitly tracked dispute or conflicting claims between sources."""
    id: str
    record_id: str
    conflicting_claim: str
    source_a: str
    source_b: str
    status: str = "active"  # 'active', 'resolved'
    notes: str = ""
    created_at: str = ""
    resolved_at: Optional[str] = None


@dataclass
class KnowledgeRelationRecord:
    """Explicit conceptual relationship between two knowledge entries."""
    id: str
    source_record_id: str
    target_record_id: str
    relation_type: str
    created_at: str = ""


@dataclass
class DuplicateMatchResult:
    """Result of duplicate and overlap detection."""
    match_type: DuplicateType
    similarity_score: float
    existing_record: Optional[KnowledgeRecord] = None
    message: str = ""


@dataclass
class KnowledgeSearchResult:
    """Ranked search result with relevance details."""
    record: KnowledgeRecord
    relevance_score: float
    matched_terms: list[str] = field(default_factory=list)
    is_fts_match: bool = False
    related_records: list[KnowledgeRecord] = field(default_factory=list)


@dataclass
class KnowledgeStats:
    """Subsystem metrics and diagnostics."""
    total_records: int = 0
    verified_count: int = 0
    unverified_count: int = 0
    pending_count: int = 0
    disputed_count: int = 0
    outdated_count: int = 0
    rejected_count: int = 0
    categories_count: int = 0
    total_conflicts: int = 0
    total_versions: int = 0
