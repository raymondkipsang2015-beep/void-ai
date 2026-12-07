"""Main application window for VOID AI desktop assistant."""

from __future__ import annotations

import sys
from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from void_ai.background.task_manager import BackgroundTaskManager, get_task_manager
from void_ai.config.settings import AppSettings, get_settings
from void_ai.core.engine import VoidEngine, get_engine
from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.diagnostics.logging_config import get_logger
from void_ai.ui.chat_view import ChatView
from void_ai.ui.settings_view import SettingsView
from void_ai.ui.status_view import StatusView
from void_ai.ui.styles import DARK_THEME_QSS

logger = get_logger("ui.main_window")


class MainWindow(QMainWindow):
    """Main desktop application window for VOID AI."""

    def __init__(
        self,
        engine: Optional[VoidEngine] = None,
        settings: Optional[AppSettings] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.engine = engine or get_engine()
        self.settings = settings or get_settings()
        self.task_manager = get_task_manager()

        self._init_window()
        self._init_tabs()
        self._init_status_bar()

    def _init_window(self) -> None:
        self.setWindowTitle("VOID AI — Independent Desktop Artificial Intelligence Assistant")
        self.resize(1100, 750)
        self.setMinimumSize(850, 600)
        self.setStyleSheet(DARK_THEME_QSS)

    def _init_tabs(self) -> None:
        self.tabs = QTabWidget(self)
        self.setCentralWidget(self.tabs)

        # 1. Chat Tab
        self.chat_view = ChatView(engine=self.engine)
        self.tabs.addTab(self.chat_view, "Conversation")

        # 2. Personal Memory Tab (VOID PERSONAL MEMORY ENGINE - System A)
        from void_ai.ui.memory_view import MemoryView
        self.memory_view = MemoryView(memory_manager=self.engine.memory_manager)
        self.tabs.addTab(self.memory_view, "Personal Memory")

        # 3. General Knowledge Tab (VOID GENERAL KNOWLEDGE ENGINE - System B)
        from void_ai.ui.knowledge_view import KnowledgeView
        self.knowledge_view = KnowledgeView(knowledge_manager=self.engine.knowledge_manager)
        self.tabs.addTab(self.knowledge_view, "General Knowledge")

        # 4. System Status Tab
        self.status_view = StatusView(
            db=self.engine.db,
            provider_manager=self.engine.provider_manager,
            task_manager=self.task_manager,
            settings=self.settings,
        )
        self.tabs.addTab(self.status_view, "System Health & Diagnostics")

        # 5. Settings Tab
        self.settings_view = SettingsView(
            settings=self.settings,
            provider_manager=self.engine.provider_manager,
        )
        self.settings_view.settings_updated.connect(self._on_settings_updated)
        self.tabs.addTab(self.settings_view, "Provider & Settings")

    def _init_status_bar(self) -> None:
        self.status_bar = QStatusBar(self)
        self.setStatusBar(self.status_bar)

        self.sb_provider_lbl = QLabel(
            f"Provider: {self.settings.active_provider} ({self.settings.active_model})"
        )
        self.sb_provider_lbl.setStyleSheet("color: #38BDF8; font-weight: 500; margin-right: 15px;")
        self.status_bar.addPermanentWidget(self.sb_provider_lbl)

        self.sb_db_lbl = QLabel("PM DB: void_ai.db (Active)")
        self.sb_db_lbl.setStyleSheet("color: #10B981; font-weight: 500; margin-right: 15px;")
        self.status_bar.addPermanentWidget(self.sb_db_lbl)

        self.sb_gk_lbl = QLabel("GK DB: void_knowledge.db (Active)")
        self.sb_gk_lbl.setStyleSheet("color: #06B6D4; font-weight: 500; margin-right: 15px;")
        self.status_bar.addPermanentWidget(self.sb_gk_lbl)

        self.sb_mem_lbl = QLabel("Dual Memory: Isolated")
        self.sb_mem_lbl.setStyleSheet("color: #818CF8; font-weight: 500; margin-right: 15px;")
        self.status_bar.addPermanentWidget(self.sb_mem_lbl)

        self.status_bar.showMessage("VOID AI Ready.")

    def _on_settings_updated(self) -> None:
        self.sb_provider_lbl.setText(
            f"Provider: {self.settings.active_provider} ({self.settings.active_model})"
        )
        self.chat_view.provider_pill.setText(
            f"Provider: {self.settings.active_provider.capitalize()} ({self.settings.active_model})"
        )
        self.status_view.refresh_diagnostics()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Handle clean application shutdown."""
        logger.info("Application close event triggered. Initiating graceful shutdown...")
        try:
            # Stop any ongoing streaming
            if hasattr(self.chat_view, "active_worker") and self.chat_view.active_worker:
                if self.chat_view.active_worker.isRunning():
                    self.chat_view.active_worker.cancel()
                    self.chat_view.active_worker.wait(1000)

            # Shutdown background task executor safely
            self.task_manager.shutdown(wait=False)

            # Close database connections
            self.engine.db.close()
            if hasattr(self.engine, "knowledge_manager") and self.engine.knowledge_manager:
                self.engine.knowledge_manager.db.close()
            logger.info("Application resources successfully released.")
        except Exception as e:
            logger.error(f"Error during shutdown: {e}")

        event.accept()
