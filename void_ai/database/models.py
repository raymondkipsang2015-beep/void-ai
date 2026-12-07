"""Domain entity data models for VOID AI local storage."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional


@dataclass
class ConversationRecord:
    id: str
    title: str
    created_at: str
    updated_at: str
    provider: str
    model: str
    status: str = "active"
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata)


@dataclass
class MessageRecord:
    id: str
    conversation_id: str
    role: str  # "user", "assistant", "system"
    content: str
    created_at: str
    provider: Optional[str] = None
    model: Optional[str] = None
    tokens_used: Optional[int] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata)


@dataclass
class PersonalMemoryRecord:
    """Isolated personal memory entity associated with an individual user."""
    id: str  # Prefixed with "pm_"
    user_id: str
    memory_type: str  # "preference", "fact", "summary", "instruction"
    key: str
    content: str
    confidence: float
    created_at: str
    updated_at: str
    source: str = "conversation"
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata)


@dataclass
class GeneralKnowledgeRecord:
    """Independent reusable general knowledge entity."""
    id: str  # Prefixed with "gk_"
    category: str  # "programming", "science", "math", "troubleshooting", "general"
    topic: str
    title: str
    content: str
    verified: bool
    created_at: str
    updated_at: str
    source: str = "curated"
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def tags_json(self) -> str:
        return json.dumps(self.tags)

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata)


@dataclass
class BackgroundJobRecord:
    id: str
    job_type: str
    status: str  # "pending", "running", "completed", "failed", "cancelled"
    created_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3
    error_message: Optional[str] = None
    payload: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] = field(default_factory=dict)

    @property
    def payload_json(self) -> str:
        return json.dumps(self.payload)

    @property
    def result_json(self) -> str:
        return json.dumps(self.result)


@dataclass
class SystemEventRecord:
    id: str
    event_type: str
    severity: str  # "INFO", "WARNING", "ERROR"
    message: str
    created_at: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata)


@dataclass
class TrainingDatasetRecord:
    """Prepared schema for future Model Training Integration (Part 7)."""
    id: str
    name: str
    description: str
    sample_count: int
    status: str  # "draft", "validated", "ready", "archived"
    created_at: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata)
