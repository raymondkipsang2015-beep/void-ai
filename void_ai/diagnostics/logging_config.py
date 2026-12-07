"""Structured logging configuration for VOID AI with automatic secret sanitization.

Features:
- Rotating file handler with bounded disk footprint.
- Console output with clear formatting.
- Automatic redaction of sensitive credentials.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from void_ai.security.secrets import secrets


class SanitizingFilter(logging.Filter):
    """Logging filter that scrubs sensitive keys and tokens from log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = secrets.sanitize_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: (secrets.sanitize_text(v) if isinstance(v, str) else v)
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    secrets.sanitize_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
        return True


_LOGGING_INITIALIZED = False


def setup_logging(
    log_file_path: Optional[Path] = None,
    log_level: str = "INFO",
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 5,
) -> logging.Logger:
    """Initialize structured logging for VOID AI."""
    global _LOGGING_INITIALIZED

    root_logger = logging.getLogger("void_ai")
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    root_logger.setLevel(numeric_level)

    # Avoid duplicate handlers if setup_logging is called multiple times
    if _LOGGING_INITIALIZED:
        return root_logger

    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s:%(funcName)s:%(lineno)d] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    sanitizer = SanitizingFilter()

    # Console Handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.addFilter(sanitizer)
    console_handler.setLevel(numeric_level)
    root_logger.addHandler(console_handler)

    # Rotating File Handler
    if log_file_path:
        log_file_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            filename=str(log_file_path),
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(sanitizer)
        file_handler.setLevel(numeric_level)
        root_logger.addHandler(file_handler)

    _LOGGING_INITIALIZED = True
    root_logger.info("VOID AI logging system initialized successfully.")
    return root_logger


def get_logger(subsystem: str) -> logging.Logger:
    """Retrieve a namespaced child logger."""
    return logging.getLogger(f"void_ai.{subsystem}")
