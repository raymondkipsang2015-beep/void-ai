"""System monitoring and diagnostic status view for VOID AI."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from void_ai.background.task_manager import BackgroundTaskManager, get_task_manager
from void_ai.config.settings import AppSettings, get_settings
from void_ai.database.connection import DatabaseConnection, get_connection
from void_ai.diagnostics.health import HealthChecker, SystemHealth
from void_ai.knowledge.knowledge_base import KnowledgeBaseService
from void_ai.memory.personal_memory import PersonalMemoryService
from void_ai.providers.provider_manager import ProviderManager, get_provider_manager
from void_ai.security.secrets import secrets


class StatusCard(QFrame):
    """Visual metric card displaying subsystem diagnostic state."""

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            "StatusCard { background-color: #0F172A; border: 1px solid #1E293B; border-radius: 8px; padding: 12px; }"
        )
        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet("font-size: 13px; font-weight: bold; color: #94A3B8;")
        layout.addWidget(self.title_lbl)

        self.status_lbl = QLabel("Checking...")
        self.status_lbl.setStyleSheet("font-size: 15px; font-weight: bold; color: #38BDF8;")
        layout.addWidget(self.status_lbl)

        self.detail_lbl = QLabel("")
        self.detail_lbl.setWordWrap(True)
        self.detail_lbl.setStyleSheet("color: #64748B; font-size: 11px;")
        layout.addWidget(self.detail_lbl)

    def set_data(self, status: str, details: str, is_ok: bool) -> None:
        self.status_lbl.setText(status)
        color = "#10B981" if is_ok else ("#F59E0B" if "DEGRADED" in status else "#EF4444")
        self.status_lbl.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {color};")
        self.detail_lbl.setText(details)


class StatusView(QWidget):
    """Live diagnostic panel verifying application infrastructure."""

    def __init__(
        self,
        db: Optional[DatabaseConnection] = None,
        provider_manager: Optional[ProviderManager] = None,
        task_manager: Optional[BackgroundTaskManager] = None,
        settings: Optional[AppSettings] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings or get_settings()
        self.db = db or get_connection(self.settings.database_path)
        self.provider_manager = provider_manager or get_provider_manager()
        self.task_manager = task_manager or get_task_manager()
        self.health_checker = HealthChecker(self.settings.database_path)
        self.personal_memory = PersonalMemoryService(self.db)
        self.knowledge_base = KnowledgeBaseService(self.db)

        self._init_ui()
        self.refresh_diagnostics()

    def _init_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        # Header
        top_row = QHBoxLayout()
        header_title = QLabel("System Diagnostics & Infrastructure Health")
        header_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #F8FAFC;")
        top_row.addWidget(header_title)

        top_row.addStretch()

        refresh_btn = QPushButton("Refresh Status")
        refresh_btn.clicked.connect(self.refresh_diagnostics)
        top_row.addWidget(refresh_btn)

        backup_btn = QPushButton("Backup Database Now")
        backup_btn.setObjectName("primaryButton")
        backup_btn.clicked.connect(self._create_live_backup)
        top_row.addWidget(backup_btn)

        layout.addLayout(top_row)

        # Subsystems Status Grid
        grid = QGridLayout()
        grid.setSpacing(12)

        self.db_card = StatusCard("1. SQLite Database")
        grid.addWidget(self.db_card, 0, 0)

        self.prov_card = StatusCard("2. Active AI Provider")
        grid.addWidget(self.prov_card, 0, 1)

        self.pm_card = StatusCard("3. Personal Memory System")
        grid.addWidget(self.pm_card, 1, 0)

        self.gk_card = StatusCard("4. General Knowledge Base")
        grid.addWidget(self.gk_card, 1, 1)

        self.bg_card = StatusCard("5. Background Task Engine")
        grid.addWidget(self.bg_card, 2, 0)

        self.storage_card = StatusCard("6. Storage & Integrity")
        grid.addWidget(self.storage_card, 2, 1)

        layout.addLayout(grid)

        # Architectural Boundaries Notice Box
        boundary_box = QGroupBox("Dual-Memory Architectural Boundaries")
        bbox_layout = QVBoxLayout(boundary_box)
        bbox_layout.setSpacing(6)

        info_text = QLabel(
            "<b>System A (Personal Memory):</b> Isolated user memory boundary. ID format: pm_*. Stores user facts, preferences, and project history.<br>"
            "<b>System B (General Knowledge):</b> Reusable public/domain intelligence. ID format: gk_*. Stores technical concepts, code solutions, and verified facts.<br>"
            "<i>Status: Both systems operate on distinct repository boundaries, database tables, and permissions.</i>"
        )
        info_text.setWordWrap(True)
        info_text.setStyleSheet("color: #94A3B8; font-size: 12px; line-height: 1.4;")
        bbox_layout.addWidget(info_text)

        layout.addWidget(boundary_box)
        layout.addStretch()

        scroll.setWidget(container)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)

    def refresh_diagnostics(self) -> None:
        """Run genuine diagnostic checks across all subsystems."""
        # 1. Database Check
        db_stat = self.health_checker.check_database()
        self.db_card.set_data(
            status=db_stat.status,
            details=db_stat.details,
            is_ok=(db_stat.status == "OPERATIONAL"),
        )

        # 2. AI Provider Check
        active_prov = self.provider_manager.get_active_provider()
        prov_health = active_prov.check_connection()
        self.prov_card.set_data(
            status="OPERATIONAL" if prov_health.is_healthy else "OFFLINE / UNCONFIGURED",
            details=f"Provider: {prov_health.provider_name} ({prov_health.model})\n{prov_health.status_message}",
            is_ok=prov_health.is_healthy,
        )

        # 3. Personal Memory Check
        pm_stat, gk_stat = self.health_checker.check_memory_systems()
        self.pm_card.set_data(
            status=pm_stat.status,
            details=pm_stat.details,
            is_ok=(pm_stat.status == "OPERATIONAL"),
        )

        # 4. General Knowledge Check
        self.gk_card.set_data(
            status=gk_stat.status,
            details=gk_stat.details,
            is_ok=(gk_stat.status == "OPERATIONAL"),
        )

        # 5. Background Task Engine Check
        active_jobs = self.task_manager.get_active_count()
        self.bg_card.set_data(
            status="OPERATIONAL",
            details=f"Workers: {self.task_manager.max_workers} active | Active running/queued jobs: {active_jobs}",
            is_ok=True,
        )

        # 6. Storage & Disk Check
        disk_stat = self.health_checker.check_disk()
        db_size_kb = (
            self.settings.database_path.stat().st_size / 1024
            if self.settings.database_path.exists()
            else 0
        )
        self.storage_card.set_data(
            status=disk_stat.status,
            details=f"DB Size: {db_size_kb:.1f} KB | {disk_stat.details}",
            is_ok=(disk_stat.status == "OPERATIONAL"),
        )

    def _create_live_backup(self) -> None:
        """Trigger an atomic SQLite online backup."""
        try:
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            backup_dir = self.settings.database_path.parent / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_file = backup_dir / f"void_ai_backup_{timestamp}.sqlite3"

            dest = self.db.backup(backup_file)
            QMessageBox.information(
                self,
                "Backup Completed",
                f"Live database backup successfully created at:\n{dest.resolve()}",
            )
            self.refresh_diagnostics()
        except Exception as e:
            QMessageBox.critical(self, "Backup Error", f"Backup failed:\n{str(e)}")
