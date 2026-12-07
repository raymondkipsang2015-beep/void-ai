"""Export, backup, and restore routines for VOID General Knowledge.

Supports JSON, CSV formats, and transactional SQLite backups.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, List, Optional

from void_ai.config.environment import find_project_root
from void_ai.diagnostics.logging_config import get_logger
from void_ai.knowledge.knowledge_database import KnowledgeDatabase
from void_ai.knowledge.knowledge_models import KnowledgeRecord

logger = get_logger("knowledge.exporter")


class KnowledgeExporter:
    """Manages knowledge exports and database backup/restoration workflows."""

    def __init__(self, db: KnowledgeDatabase) -> None:
        self.db = db

    def export_to_json(
        self,
        output_path: Optional[Path] = None,
        category: Optional[str] = None,
        verification_status: Optional[str] = None,
    ) -> Path:
        """Export general knowledge records to a structured JSON file."""
        if output_path is None:
            root = find_project_root()
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            output_path = root / "data" / f"knowledge_export_{timestamp}.json"

        output_path.parent.mkdir(parents=True, exist_ok=True)

        records, total = self.db.list_records(
            category=category,
            verification_status=verification_status,
            limit=10000,
        )
        categories = self.db.list_categories()
        stats = self.db.get_stats()

        export_data = {
            "version": "1.0",
            "exported_at": datetime.utcnow().isoformat(),
            "total_records": len(records),
            "stats": {
                "total_records": stats.total_records,
                "verified_count": stats.verified_count,
                "unverified_count": stats.unverified_count,
                "disputed_count": stats.disputed_count,
            },
            "categories": [
                {
                    "slug": c.slug,
                    "name": c.name,
                    "description": c.description,
                    "is_canonical": c.is_canonical,
                }
                for c in categories
            ],
            "records": [r.to_dict() for r in records],
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)

        logger.info(f"Exported {len(records)} knowledge records to JSON: {output_path}")
        return output_path

    def export_to_csv(
        self,
        output_path: Optional[Path] = None,
        category: Optional[str] = None,
        verification_status: Optional[str] = None,
    ) -> Path:
        """Export general knowledge records to a tabular CSV file."""
        if output_path is None:
            root = find_project_root()
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            output_path = root / "data" / f"knowledge_export_{timestamp}.csv"

        output_path.parent.mkdir(parents=True, exist_ok=True)

        records, _ = self.db.list_records(
            category=category,
            verification_status=verification_status,
            limit=10000,
        )

        fieldnames = [
            "id",
            "title",
            "subject",
            "category",
            "subcategory",
            "source",
            "source_url",
            "verification_status",
            "confidence",
            "importance",
            "version",
            "created_at",
            "updated_at",
            "content",
        ]

        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                status_str = (
                    r.verification_status.value
                    if hasattr(r.verification_status, "value")
                    else str(r.verification_status)
                )
                writer.writerow({
                    "id": r.id,
                    "title": r.title,
                    "subject": r.subject,
                    "category": r.category,
                    "subcategory": r.subcategory,
                    "source": r.source,
                    "source_url": r.source_url,
                    "verification_status": status_str,
                    "confidence": r.confidence,
                    "importance": r.importance,
                    "version": r.version,
                    "created_at": r.created_at,
                    "updated_at": r.updated_at,
                    "content": r.content.replace("\n", " "),
                })

        logger.info(f"Exported {len(records)} knowledge records to CSV: {output_path}")
        return output_path

    def create_database_backup(self, backup_dir: Optional[Path] = None) -> Path:
        """Create a full timestamped SQLite database backup."""
        if backup_dir is None:
            root = find_project_root()
            backup_dir = root / "data" / "backups"

        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        backup_file = backup_dir / f"void_knowledge_backup_{timestamp}.db"

        return self.db.backup_database(backup_file)

    def restore_database_backup(self, backup_file: Path) -> bool:
        """Safely restore database from an existing backup."""
        return self.db.restore_database(backup_file)
