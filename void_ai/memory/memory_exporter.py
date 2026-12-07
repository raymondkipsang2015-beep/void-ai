"""Export personal memories to structured JSON and tabular CSV files."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import List
from void_ai.memory.memory_models import PersonalMemoryItem
from void_ai.security.permissions import Permission, permissions


class MemoryExporter:
    """Exports personal memories into standardized portable formats."""

    @classmethod
    def export_json(cls, memories: list[PersonalMemoryItem], target_path: Path | str) -> Path:
        """Export memories to structured JSON."""
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        dest = Path(target_path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        payload = {
            "application": "VOID AI",
            "version": "0.2.0",
            "type": "personal_memory_export",
            "total_records": len(memories),
            "records": [m.to_dict() for m in memories],
        }

        with open(dest, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

        return dest

    @classmethod
    def export_csv(cls, memories: list[PersonalMemoryItem], target_path: Path | str) -> Path:
        """Export memories to tabular CSV."""
        permissions.require(Permission.READ_PERSONAL_MEMORY)
        dest = Path(target_path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        fieldnames = [
            "id", "user_id", "category", "title", "content", "importance",
            "confidence", "privacy_level", "status", "source", "version",
            "created_at", "updated_at", "last_accessed", "expires_at"
        ]

        with open(dest, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for m in memories:
                writer.writerow(m.to_dict())

        return dest
