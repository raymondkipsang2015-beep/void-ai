"""Thread-safe SQLite connection manager with WAL mode, transactions, and backups."""

from __future__ import annotations

import os
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from void_ai.diagnostics.logging_config import get_logger

logger = get_logger("database.connection")


class DatabaseConnection:
    """Manages SQLite connections, transactions, and backups."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self._local = threading.local()
        self._lock = threading.Lock()

    def get_raw_connection(self) -> sqlite3.Connection:
        """Get or create a thread-local SQLite connection."""
        if not hasattr(self._local, "connection") or self._local.connection is None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(
                str(self.db_path),
                timeout=10.0,
                detect_types=sqlite3.PARSE_DECLTYPES,
                check_same_thread=False,
            )
            conn.row_factory = sqlite3.Row
            # Enable WAL mode for high concurrency
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            self._local.connection = conn
            logger.debug(f"Created new thread-local SQLite connection for thread {threading.get_ident()}")
        return self._local.connection

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Cursor, None, None]:
        """Context manager providing an atomic database transaction with automatic rollback."""
        conn = self.get_raw_connection()
        cursor = conn.cursor()
        try:
            yield cursor
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Transaction rolled back due to error: {e}", exc_info=True)
            raise

    def close(self) -> None:
        """Close connection for current thread."""
        if hasattr(self._local, "connection") and self._local.connection is not None:
            try:
                self._local.connection.close()
            except Exception:
                pass
            self._local.connection = None

    def backup(self, target_backup_path: Path | str) -> Path:
        """Create a live, non-blocking online backup of the SQLite database."""
        dest_path = Path(target_backup_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)

        source_conn = self.get_raw_connection()
        dest_conn = sqlite3.connect(str(dest_path))
        try:
            with dest_conn:
                source_conn.backup(dest_conn, pages=100)
            logger.info(f"Database successfully backed up to {dest_path}")
            return dest_path
        finally:
            dest_conn.close()

    def check_integrity(self) -> bool:
        """Run SQLite PRAGMA integrity_check."""
        conn = self.get_raw_connection()
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check;")
        result = cursor.fetchone()
        is_ok = bool(result and result[0] == "ok")
        if not is_ok:
            logger.warning(f"Integrity check reported issues: {result}")
        return is_ok


_GLOBAL_DB: Optional[DatabaseConnection] = None


def get_connection(db_path: Optional[Path | str] = None) -> DatabaseConnection:
    """Get or create singleton DatabaseConnection."""
    global _GLOBAL_DB
    if db_path is not None:
        target_path = Path(db_path)
        if _GLOBAL_DB is None or _GLOBAL_DB.db_path.resolve() != target_path.resolve():
            _GLOBAL_DB = DatabaseConnection(target_path)
        return _GLOBAL_DB

    if _GLOBAL_DB is None:
        from void_ai.config.settings import get_settings
        _GLOBAL_DB = DatabaseConnection(get_settings().database_path)
    return _GLOBAL_DB
