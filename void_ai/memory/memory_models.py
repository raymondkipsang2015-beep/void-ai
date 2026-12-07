"""Domain models, enums, and data contracts for the VOID Personal Memory Engine."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class MemoryCategory(str, Enum):
    """Specific categories for personal user memory."""
    USER_PREFERENCES = "user_preferences"
    USER_INSTRUCTIONS = "user_instructions"
    USER_PROFILE_CONTEXT = "user_profile_context"
    ONGOING_PROJECTS = "ongoing_projects"
    PROJECT_CONFIGURATIONS = "project_configurations"
    PROJECT_DECISIONS = "project_decisions"
    PREVIOUS_TASKS = "previous_tasks"
    IMPORTANT_CONVERSATION_CONTEXT = "important_conversation_context"
    TECHNICAL_ENVIRONMENT = "technical_environment"
    WORKFLOW_PREFERENCES = "workflow_preferences"
    LEARNING_PROGRESS = "learning_progress"
    USER_CORRECTIONS = "user_corrections"
    TEMPORARY_CONTEXT = "temporary_context"

    @classmethod
    def display_name(cls, value: str) -> str:
        names = {
            cls.USER_PREFERENCES: "User Preferences",
            cls.USER_INSTRUCTIONS: "User Instructions",
            cls.USER_PROFILE_CONTEXT: "User Profile Context",
            cls.ONGOING_PROJECTS: "Ongoing Projects",
            cls.PROJECT_CONFIGURATIONS: "Project Configurations",
            cls.PROJECT_DECISIONS: "Project Decisions",
            cls.PREVIOUS_TASKS: "Previous Tasks",
            cls.IMPORTANT_CONVERSATION_CONTEXT: "Important Context",
            cls.TECHNICAL_ENVIRONMENT: "Technical Environment",
            cls.WORKFLOW_PREFERENCES: "Workflow Preferences",
            cls.LEARNING_PROGRESS: "Learning Progress",
            cls.USER_CORRECTIONS: "User Corrections",
            cls.TEMPORARY_CONTEXT: "Temporary Context",
        }
        return names.get(value, value.replace("_", " ").title())


class MemoryImportance(str, Enum):
    """Importance and priority classifications for memory retention."""
    CRITICAL = "critical"      # Permanent instructions, never auto-expire
    HIGH = "high"              # Active project details, stable preferences
    NORMAL = "normal"          # Useful general context
    LOW = "low"                # Casual mentions
    TEMPORARY = "temporary"    # Expiring information

    @property
    def score(self) -> float:
        scores = {
            self.CRITICAL: 1.0,
            self.HIGH: 0.8,
            self.NORMAL: 0.5,
            self.LOW: 0.2,
            self.TEMPORARY: 0.1,
        }
        return scores.get(self, 0.5)


class MemoryStatus(str, Enum):
    """Lifecycle status of a personal memory."""
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"
    PENDING_APPROVAL = "pending_approval"


class PrivacyLevel(str, Enum):
    """Privacy classification for sensitive personal data."""
    STANDARD = "standard"
    SENSITIVE = "sensitive"
    PRIVATE = "private"


class CaptureMode(str, Enum):
    """Memory capture behavioral policy."""
    AUTOMATIC = "automatic"
    REQUIRE_APPROVAL = "require_approval"
    EXPLICIT_ONLY = "explicit_only"
    DISABLED = "disabled"


@dataclass
class PersonalMemoryItem:
    """Rich domain representation of a personal memory record."""
    id: str  # Format: pm_<hex>
    user_id: str
    category: MemoryCategory
    title: str
    content: str
    importance: MemoryImportance = MemoryImportance.NORMAL
    confidence: float = 1.0
    privacy_level: PrivacyLevel = PrivacyLevel.STANDARD
    status: MemoryStatus = MemoryStatus.ACTIVE
    source: str = "conversation"
    source_id: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_accessed: Optional[str] = None
    expires_at: Optional[str] = None
    version: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_expired(self) -> bool:
        if not self.expires_at:
            return False
        try:
            exp = datetime.fromisoformat(self.expires_at)
            return datetime.utcnow() > exp
        except Exception:
            return False

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "category": self.category.value,
            "title": self.title,
            "content": self.content,
            "importance": self.importance.value,
            "confidence": self.confidence,
            "privacy_level": self.privacy_level.value,
            "status": self.status.value,
            "source": self.source,
            "source_id": self.source_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_accessed": self.last_accessed,
            "expires_at": self.expires_at,
            "version": self.version,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PersonalMemoryItem:
        meta = data.get("metadata", {})
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except Exception:
                meta = {}

        return cls(
            id=data["id"],
            user_id=data["user_id"],
            category=MemoryCategory(data.get("category", "user_preferences")),
            title=data.get("title", "Untitled Memory"),
            content=data.get("content", ""),
            importance=MemoryImportance(data.get("importance", "normal")),
            confidence=float(data.get("confidence", 1.0)),
            privacy_level=PrivacyLevel(data.get("privacy_level", "standard")),
            status=MemoryStatus(data.get("status", "active")),
            source=data.get("source", "conversation"),
            source_id=data.get("source_id"),
            created_at=data.get("created_at", datetime.utcnow().isoformat()),
            updated_at=data.get("updated_at", datetime.utcnow().isoformat()),
            last_accessed=data.get("last_accessed"),
            expires_at=data.get("expires_at"),
            version=int(data.get("version", 1)),
            metadata=meta,
        )


@dataclass
class MemoryHistoryItem:
    """Historical version snapshot of a personal memory."""
    id: str
    memory_id: str
    version: int
    title: str
    content: str
    category: MemoryCategory
    importance: MemoryImportance
    change_reason: str
    updated_at: str
    modified_by: str = "system"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "memory_id": self.memory_id,
            "version": self.version,
            "title": self.title,
            "content": self.content,
            "category": self.category.value,
            "importance": self.importance.value,
            "change_reason": self.change_reason,
            "updated_at": self.updated_at,
            "modified_by": self.modified_by,
        }


@dataclass
class ExtractedMemoryCandidate:
    """Candidate memory extracted from conversation text prior to persistence."""
    category: MemoryCategory
    title: str
    content: str
    importance: MemoryImportance
    confidence: float
    is_sensitive: bool = False
    is_temporary: bool = False
    is_negative_intent: bool = False  # e.g., "Do not remember this"
    project_scope: Optional[str] = None  # Specific project tag if contextual
    raw_trigger: str = ""


@dataclass
class MemoryRetrievalResult:
    """Scored memory retrieval match."""
    item: PersonalMemoryItem
    score: float
    match_reasons: list[str] = field(default_factory=list)


@dataclass
class MemoryStats:
    """Dashboard metrics for the Personal Memory Engine."""
    total_memories: int
    active_memories: int
    archived_memories: int
    temporary_memories: int
    pending_approvals: int
    critical_or_high_memories: int
    by_category: dict[str, int]
    database_size_kb: float
