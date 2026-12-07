"""Structured memory extraction engine transforming raw conversational text into memory candidates."""

from __future__ import annotations

import re
from typing import List, Optional
from void_ai.memory.memory_classifier import MemoryClassifier
from void_ai.memory.memory_models import (
    ExtractedMemoryCandidate,
    MemoryCategory,
    MemoryImportance,
)


class MemoryExtractor:
    """Extracts candidate memory records from user conversation messages."""

    PROJECT_EXCEPTION_PATTERN = re.compile(
        r"\b(for this (particular|specific)?\s*project|in this project|for this task|for this one)\b",
        re.IGNORECASE,
    )

    @classmethod
    def extract_candidates(cls, message_text: str) -> list[ExtractedMemoryCandidate]:
        """Analyze message text and extract potential memory records."""
        clean_text = message_text.strip()
        if not clean_text or len(clean_text) < 5:
            return []

        # 1. Check for explicit negative intent
        if MemoryClassifier.is_negative_intent(clean_text):
            return [
                ExtractedMemoryCandidate(
                    category=MemoryCategory.TEMPORARY_CONTEXT,
                    title="Excluded Memory",
                    content=clean_text,
                    importance=MemoryImportance.TEMPORARY,
                    confidence=0.0,
                    is_negative_intent=True,
                    raw_trigger="negative_intent_detected",
                )
            ]

        # 2. Check for sensitive credentials
        if MemoryClassifier.contains_sensitive_credentials(clean_text):
            return [
                ExtractedMemoryCandidate(
                    category=MemoryCategory.USER_PROFILE_CONTEXT,
                    title="Sensitive Content Blocked",
                    content="<redacted_credentials>",
                    importance=MemoryImportance.LOW,
                    confidence=0.0,
                    is_sensitive=True,
                    raw_trigger="sensitive_credentials_detected",
                )
            ]

        candidates: list[ExtractedMemoryCandidate] = []

        # 3. Check for Project-Specific Exception vs General Preference
        is_project_exception = bool(cls.PROJECT_EXCEPTION_PATTERN.search(clean_text))
        category, importance, confidence = MemoryClassifier.classify_intent(clean_text)

        if is_project_exception:
            # Reclassify as project-specific decision rather than mutating general preferences
            category = MemoryCategory.PROJECT_DECISIONS
            importance = MemoryImportance.HIGH
            title = cls._generate_title(clean_text, category, is_exception=True)
            candidates.append(
                ExtractedMemoryCandidate(
                    category=category,
                    title=title,
                    content=clean_text,
                    importance=importance,
                    confidence=confidence,
                    project_scope="current_project",
                    raw_trigger=clean_text[:60],
                )
            )
            return candidates

        # 4. Standard Classification
        # Only retain if confidence meets baseline or matches recognized categories
        if confidence >= 0.70 or category in (
            MemoryCategory.USER_PREFERENCES,
            MemoryCategory.USER_INSTRUCTIONS,
            MemoryCategory.PROJECT_DECISIONS,
            MemoryCategory.ONGOING_PROJECTS,
            MemoryCategory.USER_CORRECTIONS,
            MemoryCategory.TECHNICAL_ENVIRONMENT,
        ):
            title = cls._generate_title(clean_text, category)
            candidates.append(
                ExtractedMemoryCandidate(
                    category=category,
                    title=title,
                    content=clean_text,
                    importance=importance,
                    confidence=confidence,
                    is_temporary=(category == MemoryCategory.TEMPORARY_CONTEXT),
                    raw_trigger=clean_text[:60],
                )
            )

        return candidates

    @classmethod
    def _generate_title(cls, text: str, category: MemoryCategory, is_exception: bool = False) -> str:
        """Create a concise, descriptive title for the memory."""
        if is_exception:
            return f"Project Decision: {text[:35]}..." if len(text) > 35 else f"Project Decision: {text}"

        prefix_map = {
            MemoryCategory.USER_PREFERENCES: "Preference",
            MemoryCategory.USER_INSTRUCTIONS: "Instruction",
            MemoryCategory.ONGOING_PROJECTS: "Project",
            MemoryCategory.PROJECT_DECISIONS: "Decision",
            MemoryCategory.PROJECT_CONFIGURATIONS: "Configuration",
            MemoryCategory.TECHNICAL_ENVIRONMENT: "Environment",
            MemoryCategory.USER_CORRECTIONS: "Correction",
            MemoryCategory.TEMPORARY_CONTEXT: "Temporary Note",
        }
        prefix = prefix_map.get(category, "Note")

        # Strip common sentence openers
        cleaned = re.sub(
            r"^(i prefer|my preference is|my preferred|always|never|make sure to|i am building|i chose|actually,)\s*",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip()
        summary = cleaned[:45] + ("..." if len(cleaned) > 45 else "")
        return f"{prefix}: {summary}" if summary else f"{prefix}: {text[:30]}"
