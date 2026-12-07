"""Linguistic and rule-based classifier for memory candidates and privacy boundaries."""

from __future__ import annotations

import re
from typing import Optional, Tuple
from void_ai.memory.memory_models import MemoryCategory, MemoryImportance, PrivacyLevel


class MemoryClassifier:
    """Classifies user statements into structured memory categories, importance, and privacy tiers."""

    # Patterns indicating negative intent (explicit instructions NOT to remember)
    NEGATIVE_INTENT_PATTERNS = [
        re.compile(r"\b(do not|don'?t)\s+(remember|save|record|store)\b", re.IGNORECASE),
        re.compile(r"\b(keep this out of memory|forget this|off the record|this is temporary)\b", re.IGNORECASE),
        re.compile(r"\b(do not keep in memory|ignore this in memory)\b", re.IGNORECASE),
    ]

    # Sensitive data patterns to strictly exclude
    SENSITIVE_PATTERNS = [
        re.compile(r"\b(password|passwd|secret|api[_\s]?key|access[_\s]?token|bearer\s+[a-zA-Z0-9_\-\.]+)\b", re.IGNORECASE),
        re.compile(r"\b(sk-[a-zA-Z0-9]{20,}|AIza[0-9A-Za-z-_]{35})\b"),
        re.compile(r"\b[0-9]{4}[- ]?[0-9]{4}[- ]?[0-9]{4}[- ]?[0-9]{4}\b"),  # Card numbers
    ]

    # Category classification rule sets
    INSTRUCTION_TRIGGERS = [
        re.compile(r"\b(always|never|make sure to|ensure that|you must|do not ever|please always)\b", re.IGNORECASE),
        re.compile(r"\b(when responding|in your answers|whenever I ask)\b", re.IGNORECASE),
    ]

    PREFERENCE_TRIGGERS = [
        re.compile(r"\b(i prefer|my preference|my preferred|i like to use|i love using|i usually prefer)\b", re.IGNORECASE),
        re.compile(r"\b(my favorite|i always choose|i opt for|i lean towards)\b", re.IGNORECASE),
    ]

    PROJECT_DECISION_TRIGGERS = [
        re.compile(r"\b(i have chosen|i chose|we decided on|the architectural decision is|i decided to use)\b", re.IGNORECASE),
        re.compile(r"\b(decision:|architectural choice:|we settled on)\b", re.IGNORECASE),
    ]

    ONGOING_PROJECT_TRIGGERS = [
        re.compile(r"\b(i am building|i'm developing|working on a project|my current project is|developing an?)\b", re.IGNORECASE),
        re.compile(r"\b(our app is called|the project name is|building an? independent)\b", re.IGNORECASE),
    ]

    PROJECT_CONFIG_TRIGGERS = [
        re.compile(r"\b(directory structure|folder structure|configured on port|database path is|env setting)\b", re.IGNORECASE),
        re.compile(r"\b(runs on port|config file is|environment variable)\b", re.IGNORECASE),
    ]

    TECHNICAL_ENV_TRIGGERS = [
        re.compile(r"\b(windows 11|ubuntu|linux|macos|ram|gpu|python 3\.\d+|cpu cores)\b", re.IGNORECASE),
        re.compile(r"\b(development machine has|my system specs|running on)\b", re.IGNORECASE),
    ]

    CORRECTION_TRIGGERS = [
        re.compile(r"\b(actually,|correction:|i changed my mind|instead of that|not .+ anymore)\b", re.IGNORECASE),
        re.compile(r"\b(that is outdated|update my|that was wrong)\b", re.IGNORECASE),
    ]

    TEMPORARY_TRIGGERS = [
        re.compile(r"\b(for now|just for this test|temporarily|just today|for this moment)\b", re.IGNORECASE),
    ]

    @classmethod
    def is_negative_intent(cls, text: str) -> bool:
        """Check if user explicitly requested not to save memory."""
        return any(pat.search(text) for pat in cls.NEGATIVE_INTENT_PATTERNS)

    @classmethod
    def contains_sensitive_credentials(cls, text: str) -> bool:
        """Detect passwords, private tokens, keys, or financial credentials."""
        return any(pat.search(text) for pat in cls.SENSITIVE_PATTERNS)

    @classmethod
    def classify_intent(cls, text: str) -> tuple[MemoryCategory, MemoryImportance, float]:
        """Classify statement into (category, importance, confidence)."""
        stripped = text.strip()

        # Check negative intent
        if cls.is_negative_intent(stripped):
            return MemoryCategory.TEMPORARY_CONTEXT, MemoryImportance.TEMPORARY, 0.0

        # Check corrections
        for pat in cls.CORRECTION_TRIGGERS:
            if pat.search(stripped):
                return MemoryCategory.USER_CORRECTIONS, MemoryImportance.HIGH, 0.90

        # Check instructions (highest long-term priority)
        for pat in cls.INSTRUCTION_TRIGGERS:
            if pat.search(stripped):
                return MemoryCategory.USER_INSTRUCTIONS, MemoryImportance.CRITICAL, 0.95

        # Check project decisions
        for pat in cls.PROJECT_DECISION_TRIGGERS:
            if pat.search(stripped):
                return MemoryCategory.PROJECT_DECISIONS, MemoryImportance.HIGH, 0.90

        # Check ongoing projects
        for pat in cls.ONGOING_PROJECT_TRIGGERS:
            if pat.search(stripped):
                return MemoryCategory.ONGOING_PROJECTS, MemoryImportance.HIGH, 0.88

        # Check project configurations
        for pat in cls.PROJECT_CONFIG_TRIGGERS:
            if pat.search(stripped):
                return MemoryCategory.PROJECT_CONFIGURATIONS, MemoryImportance.NORMAL, 0.85

        # Check user preferences
        for pat in cls.PREFERENCE_TRIGGERS:
            if pat.search(stripped):
                return MemoryCategory.USER_PREFERENCES, MemoryImportance.HIGH, 0.92

        # Check technical environment
        for pat in cls.TECHNICAL_ENV_TRIGGERS:
            if pat.search(stripped):
                return MemoryCategory.TECHNICAL_ENVIRONMENT, MemoryImportance.NORMAL, 0.82

        # Check temporary
        for pat in cls.TEMPORARY_TRIGGERS:
            if pat.search(stripped):
                return MemoryCategory.TEMPORARY_CONTEXT, MemoryImportance.TEMPORARY, 0.75

        # General conversational context fallback
        return MemoryCategory.IMPORTANT_CONVERSATION_CONTEXT, MemoryImportance.NORMAL, 0.50
