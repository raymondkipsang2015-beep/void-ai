"""Knowledge processor for parsing, extracting facts, categorizing, and checking duplicates.

Ensures that incoming general knowledge is structured, free of sensitive credentials
or personal memory pollution, categorized properly, and prepared for validation.
"""

from __future__ import annotations

import re
from typing import Any, List, Optional, Tuple
from uuid import uuid4

from void_ai.diagnostics.logging_config import get_logger
from void_ai.knowledge.knowledge_database import KnowledgeDatabase
from void_ai.knowledge.knowledge_models import (
    CanonicalCategory,
    DuplicateMatchResult,
    DuplicateType,
    KnowledgeRecord,
    VerificationStatus,
)

logger = get_logger("knowledge.processor")

# Sensitive tokens and credential patterns that must NEVER enter general knowledge
SENSITIVE_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret[_-]?key|access[_-]?token|bearer\s+[a-z0-9_\-\.]+)", re.IGNORECASE),
    re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*\S+", re.IGNORECASE),
    re.compile(r"(?i)-----BEGIN\s+(RSA|EC|DSA|OPENSSH|PRIVATE)\s+KEY-----", re.IGNORECASE),
]

# Personal memory indicators that belong in System A, not System B
PERSONAL_INDICATORS = [
    re.compile(r"\b(my\s+name\s+is|call\s+me|i\s+prefer|i\s+like|i\s+want\s+you\s+to\s+always)\b", re.IGNORECASE),
    re.compile(r"\b(my\s+habit|my\s+schedule|my\s+email|my\s+phone|my\s+address)\b", re.IGNORECASE),
    re.compile(r"\b(in\s+my\s+project|for\s+my\s+personal\s+code)\b", re.IGNORECASE),
]

# Category heuristic lexicons
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    CanonicalCategory.PHYSICS.value: [
        "physics", "quantum", "gravity", "relativity", "particle", "thermodynamics",
        "electromagnetism", "wavelength", "photon", "neutron", "electron", "newton",
        "einstein", "astronomy", "solar system", "planet", "galaxy", "orbit", "celestial"
    ],
    CanonicalCategory.CHEMISTRY.value: [
        "chemistry", "molecule", "atom", "reaction", "compound", "periodic table",
        "acid", "base", "covalent", "ionic", "catalyst", "polymer", "organic chemistry"
    ],
    CanonicalCategory.BIOLOGY.value: [
        "biology", "organism", "cell", "dna", "rna", "protein", "species", "evolution",
        "photosynthesis", "genetics", "ecosystem", "mitosis", "bacteria", "virus"
    ],
    CanonicalCategory.MATHEMATICS.value: [
        "mathematics", "math", "algebra", "calculus", "geometry", "theorem", "equation",
        "matrix", "integral", "derivative", "probability", "statistics", "topology"
    ],
    CanonicalCategory.COMPUTER_SCIENCE.value: [
        "computer science", "algorithm", "data structure", "complexity", "big o",
        "turing", "graph theory", "compiler", "operating system", "automata", "concurrency"
    ],
    CanonicalCategory.PROGRAMMING.value: [
        "programming", "python", "javascript", "typescript", "rust", "c++", "function",
        "class", "object-oriented", "framework", "library", "syntax", "refactoring", "debugging"
    ],
    CanonicalCategory.ARTIFICIAL_INTELLIGENCE.value: [
        "artificial intelligence", "ai", "machine learning", "deep learning", "neural network",
        "transformer", "large language model", "llm", "reinforcement learning", "supervised learning"
    ],
    CanonicalCategory.ENGINEERING.value: [
        "engineering", "mechanical", "electrical", "civil", "aerospace", "circuit",
        "stress", "strain", "infrastructure", "turbine", "thermodynamic cycle"
    ],
    CanonicalCategory.TECHNOLOGY.value: [
        "technology", "hardware", "processor", "gpu", "cpu", "networking", "protocol",
        "cloud computing", "semiconductor", "storage", "telecommunication"
    ],
    CanonicalCategory.HISTORY.value: [
        "history", "civilization", "century", "empire", "revolution", "treaty",
        "ancient", "medieval", "dynasty", "war", "renaissance", "monarchy"
    ],
    CanonicalCategory.GEOGRAPHY.value: [
        "geography", "continent", "ocean", "mountain", "river", "capital", "border",
        "climate", "topography", "equator", "hemisphere", "latitude", "longitude"
    ],
    CanonicalCategory.EDUCATION.value: [
        "education", "pedagogy", "curriculum", "teaching", "learning theory", "academic",
        "assessment", "didactic", "schooling", "university"
    ],
    CanonicalCategory.LANGUAGE.value: [
        "language", "linguistics", "grammar", "etymology", "phonology", "syntax",
        "semantics", "vocabulary", "morphology", "dialect", "idiom"
    ],
    CanonicalCategory.SCIENCE.value: [
        "science", "scientific method", "hypothesis", "experiment", "empirical",
        "observation", "theory", "laboratory"
    ],
}


class KnowledgeProcessor:
    """Processes, extracts, sanitizes, and categorizes general knowledge records."""

    def __init__(self, db: KnowledgeDatabase) -> None:
        self.db = db

    def validate_content(self, title: str, content: str) -> None:
        """Ensure knowledge content is safe and strictly non-personal."""
        combined = f"{title}\n{content}"

        # 1. Reject credentials and secrets
        for pat in SENSITIVE_PATTERNS:
            if pat.search(combined):
                raise ValueError("Knowledge rejected: contains sensitive credentials or API keys.")

        # 2. Reject personal memory statements (System A isolation)
        for pat in PERSONAL_INDICATORS:
            if pat.search(combined):
                raise ValueError(
                    "Knowledge rejected: appears to be personal user preferences or instructions. "
                    "Personal data must be stored in Personal Memory (System A), not General Knowledge."
                )

    def extract_keywords(self, title: str, content: str, max_keywords: int = 10) -> list[str]:
        """Extract salient keywords without requiring large ML models."""
        stopwords = {
            "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "with",
            "is", "are", "was", "were", "of", "by", "from", "as", "that", "this", "it",
            "which", "be", "has", "have", "had", "can", "could", "will", "would", "its",
            "also", "than", "more", "most", "such", "into", "their", "they", "we", "you"
        }
        text = f"{title} {content}".lower()
        words = re.findall(r"\b[a-z]{3,}\b", text)
        freq: dict[str, int] = {}
        for w in words:
            if w not in stopwords:
                freq[w] = freq.get(w, 0) + 1

        # Prefer words appearing in title
        title_words = set(re.findall(r"\b[a-z]{3,}\b", title.lower()))
        for tw in title_words:
            if tw in freq:
                freq[tw] += 3

        sorted_words = sorted(freq.keys(), key=lambda k: freq[k], reverse=True)
        return sorted_words[:max_keywords]

    def infer_category(self, subject: str, title: str, content: str) -> str:
        """Classify knowledge into a canonical category based on term frequencies."""
        text = f"{subject} {title} {content}".lower()

        scores: dict[str, int] = {cat: 0 for cat in CATEGORY_KEYWORDS}
        for cat, keywords in CATEGORY_KEYWORDS.items():
            for kw in keywords:
                if kw in text:
                    scores[cat] += text.count(kw) * (3 if kw in subject.lower() or kw in title.lower() else 1)

        best_cat = max(scores, key=lambda k: scores[k])
        if scores[best_cat] > 0:
            return best_cat
        return CanonicalCategory.GENERAL_KNOWLEDGE.value

    def check_duplicate(
        self,
        title: str,
        content: str,
        subject: Optional[str] = None,
        threshold_exact: float = 0.95,
        threshold_similar: float = 0.65,
    ) -> DuplicateMatchResult:
        """Detect exact duplicates, similar titles, or substantial content overlap."""
        clean_title = title.strip().lower()
        clean_content = content.strip().lower()

        # Query candidates by title words or subject
        tokens = [t for t in clean_title.split() if len(t) > 2]
        query = " ".join(tokens[:5]) if tokens else clean_title

        existing_candidates = self.db.search_keyword(query=query, limit=20)
        if not existing_candidates and subject:
            existing_candidates = self.db.search_keyword(query=subject, limit=20)

        for rec in existing_candidates:
            rec_title = rec.title.strip().lower()
            rec_content = rec.content.strip().lower()

            # 1. Exact match on title or content
            if clean_title == rec_title and clean_content == rec_content:
                return DuplicateMatchResult(
                    match_type=DuplicateType.EXACT_MATCH,
                    similarity_score=1.0,
                    existing_record=rec,
                    message=f"Exact match found with record '{rec.title}' (ID: {rec.id})",
                )

            # Title similarity via token overlap Jaccard
            title_tokens_a = set(clean_title.split())
            title_tokens_b = set(rec_title.split())
            if title_tokens_a and title_tokens_b:
                title_jaccard = len(title_tokens_a & title_tokens_b) / len(title_tokens_a | title_tokens_b)
                if title_jaccard >= threshold_exact:
                    return DuplicateMatchResult(
                        match_type=DuplicateType.EXACT_MATCH,
                        similarity_score=title_jaccard,
                        existing_record=rec,
                        message=f"Identical title matching existing record '{rec.title}' (ID: {rec.id})",
                    )
                if title_jaccard >= threshold_similar:
                    return DuplicateMatchResult(
                        match_type=DuplicateType.SIMILAR_TITLE,
                        similarity_score=title_jaccard,
                        existing_record=rec,
                        message=f"Similar title to existing record '{rec.title}' (ID: {rec.id}, Score: {title_jaccard:.2f})",
                    )

            # Content overlap via word set intersection
            content_words_a = set(re.findall(r"\b[a-z]{4,}\b", clean_content))
            content_words_b = set(re.findall(r"\b[a-z]{4,}\b", rec_content))
            if content_words_a and content_words_b:
                content_overlap = len(content_words_a & content_words_b) / min(len(content_words_a), len(content_words_b))
                if content_overlap >= 0.85:
                    return DuplicateMatchResult(
                        match_type=DuplicateType.OVERLAPPING_CONTENT,
                        similarity_score=content_overlap,
                        existing_record=rec,
                        message=f"Substantial content overlap with record '{rec.title}' (ID: {rec.id})",
                    )

        return DuplicateMatchResult(
            match_type=DuplicateType.DISTINCT,
            similarity_score=0.0,
            existing_record=None,
            message="No duplicates detected. Distinct record.",
        )

    def process_incoming_text(
        self,
        raw_text: str,
        source: str = "user_input",
        source_url: str = "",
        default_subject: str = "General",
        default_category: Optional[str] = None,
    ) -> list[KnowledgeRecord]:
        """Process structured documents, markdown, or text into structured knowledge records."""
        # Split by section headers or double newlines
        sections = re.split(r"\n{2,}|(?=^#{1,3}\s)", raw_text, flags=re.MULTILINE)
        records: list[KnowledgeRecord] = []

        for section in sections:
            clean = section.strip()
            if len(clean) < 20:
                continue

            lines = clean.splitlines()
            first_line = lines[0].strip().lstrip("#").strip()

            if len(lines) > 1:
                title = first_line[:120]
                content = "\n".join(lines[1:]).strip()
            else:
                # Single sentence or short paragraph
                sentences = re.split(r"(?<=[.!?])\s+", clean)
                title = sentences[0][:100]
                content = clean

            # Subject heuristic
            subject = default_subject
            if ":" in title:
                parts = title.split(":", 1)
                subject = parts[0].strip()
                title = parts[1].strip()

            category = default_category or self.infer_category(subject, title, content)
            keywords = self.extract_keywords(title, content)

            # Security and sanity validation
            self.validate_content(title, content)

            rec = KnowledgeRecord(
                id="",
                title=title,
                content=content,
                subject=subject,
                category=category,
                keywords=keywords,
                source=source,
                source_url=source_url,
                verification_status=VerificationStatus.UNVERIFIED,
                confidence=0.8,
                importance=3,
                version=1,
            )
            records.append(rec)

        return records
