"""Tests for module imports, structured logging, health checks, and desktop UI startup."""

from __future__ import annotations

import os
from pathlib import Path
import pytest

from void_ai.config.settings import AppSettings
from void_ai.core.engine import VoidEngine
from void_ai.database.initialization import initialize_database
from void_ai.diagnostics.health import HealthChecker
from void_ai.diagnostics.logging_config import setup_logging


def test_all_submodule_imports() -> None:
    """Verify that all core modules import cleanly with zero circular import errors."""
    import void_ai.config.environment
    import void_ai.config.settings
    import void_ai.database.connection
    import void_ai.database.initialization
    import void_ai.database.migrations
    import void_ai.database.models
    import void_ai.database.repositories
    import void_ai.security.permissions
    import void_ai.security.secrets
    import void_ai.security.validation
    import void_ai.diagnostics.health
    import void_ai.diagnostics.logging_config
    import void_ai.conversations.history
    import void_ai.conversations.manager
    import void_ai.conversations.storage
    import void_ai.memory.interfaces
    import void_ai.memory.personal_memory
    import void_ai.knowledge.interfaces
    import void_ai.knowledge.knowledge_base
    import void_ai.background.job_queue
    import void_ai.background.task_manager
    import void_ai.providers.base
    import void_ai.providers.gemini
    import void_ai.providers.openai
    import void_ai.providers.openai_compatible
    import void_ai.providers.provider_manager
    import void_ai.core.context_manager
    import void_ai.core.engine
    import void_ai.core.request_manager
    import void_ai.core.response_manager
    import void_ai.ui.styles
    import void_ai.ui.chat_view
    import void_ai.ui.settings_view
    import void_ai.ui.status_view
    import void_ai.ui.main_window


def test_structured_logging(tmp_path: Path) -> None:
    log_file = tmp_path / "test_run.log"
    logger = setup_logging(log_file_path=log_file, log_level="DEBUG")
    logger.info("Test log entry")

    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "Test log entry" in content


def test_health_checker(tmp_path: Path) -> None:
    db = initialize_database(tmp_path / "health_test.db")
    checker = HealthChecker(tmp_path / "health_test.db")
    db_stat = checker.check_database()
    assert db_stat.status == "OPERATIONAL"

    pm_stat, gk_stat = checker.check_memory_systems()
    assert pm_stat.status == "OPERATIONAL"
    assert gk_stat.status == "OPERATIONAL"


def test_headless_desktop_main_window_startup(tmp_path: Path) -> None:
    """Verify PySide6 MainWindow initializes, builds UI, and closes cleanly offscreen."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from void_ai.ui.main_window import MainWindow

    app = QApplication.instance()
    if not app:
        app = QApplication([])

    db = initialize_database(tmp_path / "ui_startup_test.db")
    engine = VoidEngine(db=db)
    window = MainWindow(engine=engine)

    assert window.windowTitle().startswith("VOID AI")
    assert window.tabs.count() == 5
    tab_names = [window.tabs.tabText(i) for i in range(5)]
    assert "General Knowledge" in tab_names

    # Create a conversation and verify UI reflects it
    conv = engine.create_conversation("UI Test Chat")
    window.chat_view.refresh_conversation_list()
    assert window.chat_view.conv_list_widget.count() >= 1

    window.close()
