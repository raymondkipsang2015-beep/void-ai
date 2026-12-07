"""Quality, credibility, and verification tracking for general knowledge.

Enforces strict rules that prevent unverified claims from being presented as facts,
tracks provenance, detects factual disputes, and records conflicts transparently.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import List, Optional, Tuple

from void_ai.diagnostics.logging_config import get_logger
from void_ai.knowledge.knowledge_database import KnowledgeDatabase
from void_ai.knowledge.knowledge_models import (
    KnowledgeConflictRecord,
    KnowledgeRecord,
    VerificationStatus,
)
from void_ai.security.permissions import Permission, permissions

logger = get_logger("knowledge.validator")


class KnowledgeValidator:
    """Manages verification lifecycle, source validation, and dispute tracking."""

    def __init__(self, db: KnowledgeDatabase) -> None:
        self.db = db

    def validate_source(self, source: str, source_url: str = "") -> Tuple[bool, str]:
        """Validate source citation credibility and format."""
        if not source or len(source.strip()) < 2:
            return False, "Source citation is required and must not be empty."

        if source_url:
            # Check for valid URL schema
            if not re.match(r"^https?://[^\s/$.?#].[^\s]*$", source_url.strip(), re.IGNORECASE):
                return False, f"Invalid source URL format: '{source_url}'"

        return True, "Source is valid."

    def verify_record(
        self,
        record_id: str,
        confidence: float = 0.95,
        notes: str = "Verified by human review",
        verifier: str = "user",
    ) -> KnowledgeRecord:
        """Mark a general knowledge record as VERIFIED with source tracking."""
        permissions.require(Permission.VERIFY_GENERAL_KNOWLEDGE)

        rec = self.db.get_record(record_id)
        if not rec:
            raise KeyError(f"Knowledge record '{record_id}' not found.")

        rec.verification_status = VerificationStatus.VERIFIED
        rec.confidence = max(0.0, min(1.0, confidence))
        rec.metadata["verified_at"] = datetime.utcnow().isoformat()
        rec.metadata["verified_by"] = verifier
        rec.metadata["verification_notes"] = notes

        updated = self.db.update_record(
            rec,
            change_summary=f"Marked as VERIFIED: {notes}",
            changed_by=verifier,
        )
        logger.info(f"Verified knowledge record {record_id} ('{updated.title}') by {verifier}")
        return updated

    def dispute_record(
        self,
        record_id: str,
        conflicting_claim: str,
        source_a: str,
        source_b: str,
        notes: str = "",
    ) -> KnowledgeConflictRecord:
        """Record a factual dispute between two sources without choosing one as true."""
        permissions.require(Permission.WRITE_GENERAL_KNOWLEDGE)

        rec = self.db.get_record(record_id)
        if not rec:
            raise KeyError(f"Knowledge record '{record_id}' not found.")

        # Update record verification status to DISPUTED
        rec.verification_status = VerificationStatus.DISPUTED
        self.db.update_record(
            rec,
            change_summary=f"Marked as DISPUTED: {conflicting_claim[:80]}",
            changed_by="validator",
        )

        conflict = self.db.record_conflict(
            record_id=record_id,
            conflicting_claim=conflicting_claim,
            source_a=source_a,
            source_b=source_b,
            notes=notes,
        )
        logger.warning(
            f"Knowledge record {record_id} marked DISPUTED due to conflict between '{source_a}' and '{source_b}'"
        )
        return conflict

    def mark_outdated(
        self, record_id: str, superseding_id: Optional[str] = None, reason: str = "Superseded"
    ) -> KnowledgeRecord:
        """Mark a record as outdated/superseded."""
        rec = self.db.get_record(record_id)
        if not rec:
            raise KeyError(f"Knowledge record '{record_id}' not found.")

        rec.verification_status = VerificationStatus.OUTDATED
        rec.metadata["outdated_reason"] = reason
        if superseding_id:
            rec.metadata["superseded_by"] = superseding_id
            if superseding_id not in rec.related_ids:
                rec.related_ids.append(superseding_id)

        updated = self.db.update_record(
            rec,
            change_summary=f"Marked as OUTDATED: {reason}",
            changed_by="validator",
        )
        return updated

    def reject_record(self, record_id: str, reason: str = "Failed validation") -> KnowledgeRecord:
        """Mark a record as REJECTED."""
        rec = self.db.get_record(record_id)
        if not rec:
            raise KeyError(f"Knowledge record '{record_id}' not found.")

        rec.verification_status = VerificationStatus.REJECTED
        rec.metadata["rejection_reason"] = reason

        updated = self.db.update_record(
            rec,
            change_summary=f"Marked as REJECTED: {reason}",
            changed_by="validator",
        )
        return updated

    def check_for_contradictions(
        self, candidate_record: KnowledgeRecord
    ) -> Optional[Tuple[KnowledgeRecord, str]]:
        """Scan existing records on same subject to identify direct contradictions."""
        candidates = self.db.search_keyword(
            query=candidate_record.subject,
            category=candidate_record.category,
            limit=10,
        )

        cand_title = candidate_record.title.lower()
        cand_content = candidate_record.content.lower()

        for existing in candidates:
            if existing.id == candidate_record.id:
                continue

            ex_title = existing.title.lower()
            ex_content = existing.content.lower()

            # Simple antonym / negation contradiction heuristics
            # e.g., "is a planet" vs "is not a planet" or "dwarf planet"
            if (
                ("not" in cand_content and "not" not in ex_content)
                or ("not" in ex_content and "not" not in cand_content)
            ):
                overlap = set(cand_title.split()) & set(ex_title.split())
                if len(overlap) >= 2:
                    return existing, f"Potential negation/contradiction detected on '{candidate_record.subject}'"

        return None
