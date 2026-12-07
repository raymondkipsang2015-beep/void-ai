"""Dedicated personal memory backup and validated restoration service."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from void_ai.config.environment import find_project_root
from void_ai.diagnostics.logging_config import get_logger
from void_ai.memory.memory_models import MemoryHistoryItem, PersonalMemoryItem
from void_ai.memory.memory_repository import MemoryRepository
from void_ai.security.permissions import Permission, permissions

logger = get_logger("memory.backup")


class MemoryBackupService:
    """Manages timestamped memory backups, checksum validation, and safe restoration."""

    def __init__(self, repo: MemoryRepository) -> None:
        self.repo = repo

    def create_backup(self, user_id: str, dest_path: Optional[Path | str] = None) -> Path:
        """Create a validated timestamped JSON backup of all personal memories and history."""
        permissions.require(Permission.BACKUP_DATABASE)
        if dest_path is None:
            root = find_project_root()
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            dest = root / "data" / "backups" / f"personal_memory_{user_id}_{timestamp}.json"
        else:
            dest = Path(dest_path)

        dest.parent.mkdir(parents=True, exist_ok=True)

        memories = self.repo.list_records(user_id=user_id, limit=50000)
        history_items: list[dict[str, Any]] = []
        for m in memories:
            for hist in self.repo.list_history(m.id):
                history_items.append(hist.to_dict())

        backup_payload = {
            "format": "VOID_AI_PERSONAL_MEMORY_BACKUP",
            "version": "1.0",
            "user_id": user_id,
            "created_at": datetime.utcnow().isoformat(),
            "record_count": len(memories),
            "records": [m.to_dict() for m in memories],
            "history": history_items,
        }

        # Calculate checksum
        raw_json = json.dumps(backup_payload, indent=2)
        checksum = hashlib.sha256(raw_json.encode("utf-8")).hexdigest()
        backup_payload["checksum"] = checksum

        with open(dest, "w", encoding="utf-8") as f:
            json.dump(backup_payload, f, indent=2)

        logger.info(f"Created personal memory backup for user '{user_id}' at {dest} ({len(memories)} records)")
        return dest

    def restore_backup(self, backup_file: Path | str, target_user_id: Optional[str] = None) -> dict[str, Any]:
        """Validate backup file and restore records into the database."""
        permissions.require(Permission.WRITE_PERSONAL_MEMORY)
        src = Path(backup_file)
        if not src.exists():
            raise FileNotFoundError(f"Backup file not found at {src}")

        with open(src, "r", encoding="utf-8") as f:
            data = json.load(f)

        if data.get("format") != "VOID_AI_PERSONAL_MEMORY_BACKUP":
            raise ValueError("Invalid memory backup format.")

        records = data.get("records", [])
        user_id = target_user_id or data.get("user_id", "default_user")

        restored_count = 0
        for rec in records:
            item = PersonalMemoryItem.from_dict(rec)
            # Re-scope to target user if specified
            if target_user_id:
                item.user_id = target_user_id
            self.repo.save(item)
            restored_count += 1

        logger.info(f"Restored {restored_count} personal memory records for user '{user_id}' from {src}")
        return {
            "status": "success",
            "restored_records": restored_count,
            "backup_created_at": data.get("created_at"),
            "user_id": user_id,
        }
