"""Database initialization entry point for VOID AI."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.database.migrations import run_migrations
from void_ai.diagnostics.logging_config import get_logger

logger = get_logger("database.initialization")


def initialize_database(db_path: Optional[Path | str] = None) -> DatabaseConnection:
    """Initialize SQLite database, apply pending migrations, and verify integrity."""
    db = get_connection(db_path)
    logger.info(f"Initializing database at {db.db_path}...")
    run_migrations(db)

    if not db.check_integrity():
        raise RuntimeError(f"Database integrity check failed for {db.db_path}!")

    logger.info("Database initialized and verified successfully.")
    return db
