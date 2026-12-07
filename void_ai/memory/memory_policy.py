"""Memory behavioral policy, privacy configurations, and persistence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel, Field

from void_ai.config.environment import find_project_root
from void_ai.memory.memory_models import CaptureMode


class MemoryPolicy(BaseModel):
    """Configuration options governing personal memory capture, privacy, and retrieval."""
    enabled: bool = Field(True, description="Master toggle for the Personal Memory Engine")
    capture_mode: CaptureMode = Field(
        CaptureMode.AUTOMATIC, description="Capture mode: automatic, require_approval, explicit_only, disabled"
    )
    active_user_id: str = Field("default_user", description="Active user namespace for memory isolation")
    max_retrieval_items: int = Field(5, ge=1, le=25, description="Max memory items injected per prompt")
    min_relevance_threshold: float = Field(
        0.20, ge=0.01, le=1.0, description="Minimum similarity/relevance score required"
    )
    temporary_retention_days: int = Field(14, ge=1, le=365, description="Days before temporary memories expire")
    excluded_categories: list[str] = Field(default_factory=list, description="Categories excluded from capture")
    sensitive_filter_enabled: bool = Field(
        True, description="Strictly block credentials, tokens, and secrets from memory"
    )
    auto_backup_enabled: bool = Field(True, description="Automatically create daily memory snapshots")


_POLICY_CACHE: Optional[MemoryPolicy] = None


def get_policy_file_path() -> Path:
    root = find_project_root()
    return root / "data" / "memory_policy.json"


def load_memory_policy() -> MemoryPolicy:
    global _POLICY_CACHE
    p_path = get_policy_file_path()
    if p_path.exists():
        try:
            with open(p_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            _POLICY_CACHE = MemoryPolicy(**data)
            return _POLICY_CACHE
        except Exception:
            pass
    _POLICY_CACHE = MemoryPolicy()
    return _POLICY_CACHE


def save_memory_policy(policy: MemoryPolicy) -> None:
    global _POLICY_CACHE
    _POLICY_CACHE = policy
    p_path = get_policy_file_path()
    p_path.parent.mkdir(parents=True, exist_ok=True)
    with open(p_path, "w", encoding="utf-8") as f:
        json.dump(policy.model_dump(), f, indent=2)


def get_memory_policy() -> MemoryPolicy:
    global _POLICY_CACHE
    if _POLICY_CACHE is None:
        _POLICY_CACHE = load_memory_policy()
    return _POLICY_CACHE
