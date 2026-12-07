"""Full Personal Memory Engine management interface for PySide6."""

from __future__ import annotations

from typing import List, Optional
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QDoubleSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from void_ai.diagnostics.logging_config import get_logger
from void_ai.memory.memory_manager import MemoryManager, get_memory_manager
from void_ai.memory.memory_models import (
    CaptureMode,
    MemoryCategory,
    MemoryImportance,
    MemoryStatus,
    PersonalMemoryItem,
)
from void_ai.memory.memory_policy import save_memory_policy
from void_ai.ui.memory_dialogs import AddEditMemoryDialog, MemoryHistoryDialog

logger = get_logger("ui.memory_view")


class MemoryMetricCard(QFrame):
    """Visual metric counter card for the personal memory dashboard."""

    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setStyleSheet(
            "MemoryMetricCard { background-color: #0F172A; border: 1px solid #1E293B; border-radius: 8px; padding: 10px; }"
        )
        layout = QVBoxLayout(self)
        layout.setSpacing(4)
        layout.setContentsMargins(10, 8, 10, 8)

        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #94A3B8;")
        layout.addWidget(self.title_lbl)

        self.val_lbl = QLabel("0")
        self.val_lbl.setStyleSheet("font-size: 18px; font-weight: bold; color: #38BDF8;")
        layout.addWidget(self.val_lbl)

    def set_value(self, val: str | int) -> None:
        self.val_lbl.setText(str(val))


class MemoryView(QWidget):
    """Desktop dashboard and control center for VOID Personal Memory Engine."""

    memories_changed = Signal()

    def __init__(self, memory_manager: Optional[MemoryManager] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.memory_manager = memory_manager or get_memory_manager()
        self._items_cache: list[PersonalMemoryItem] = []
        self._init_ui()
        self.refresh_memories()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # 1. Top Metrics Bar
        metrics_layout = QHBoxLayout()
        metrics_layout.setSpacing(10)

        self.total_card = MemoryMetricCard("TOTAL MEMORIES")
        self.active_card = MemoryMetricCard("ACTIVE")
        self.archived_card = MemoryMetricCard("ARCHIVED")
        self.critical_card = MemoryMetricCard("CRITICAL / HIGH")
        self.temporary_card = MemoryMetricCard("TEMPORARY")
        self.size_card = MemoryMetricCard("MEMORY DB SIZE")

        metrics_layout.addWidget(self.total_card)
        metrics_layout.addWidget(self.active_card)
        metrics_layout.addWidget(self.archived_card)
        metrics_layout.addWidget(self.critical_card)
        metrics_layout.addWidget(self.temporary_card)
        metrics_layout.addWidget(self.size_card)
        main_layout.addLayout(metrics_layout)

        # 2. Controls & Search Bar
        search_bar = QHBoxLayout()
        search_bar.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search personal memories by title, content, or category...")
        self.search_input.textChanged.connect(self._on_search_filter)
        search_bar.addWidget(self.search_input, stretch=2)

        self.cat_filter = QComboBox()
        self.cat_filter.addItem("All Categories", None)
        for cat in MemoryCategory:
            self.cat_filter.addItem(MemoryCategory.display_name(cat.value), cat)
        self.cat_filter.currentIndexChanged.connect(self.refresh_memories)
        search_bar.addWidget(self.cat_filter)

        self.status_filter = QComboBox()
        self.status_filter.addItem("Active Only", MemoryStatus.ACTIVE)
        self.status_filter.addItem("Archived", MemoryStatus.ARCHIVED)
        self.status_filter.addItem("Pending Approval", MemoryStatus.PENDING_APPROVAL)
        self.status_filter.addItem("All Statuses", None)
        self.status_filter.currentIndexChanged.connect(self.refresh_memories)
        search_bar.addWidget(self.status_filter)

        # Action Buttons
        add_btn = QPushButton("+ New Memory")
        add_btn.setObjectName("primaryButton")
        add_btn.clicked.connect(self._open_add_dialog)
        search_bar.addWidget(add_btn)

        export_btn = QPushButton("Export")
        export_btn.clicked.connect(self._export_memories)
        search_bar.addWidget(export_btn)

        backup_btn = QPushButton("Backup")
        backup_btn.clicked.connect(self._create_backup)
        search_bar.addWidget(backup_btn)

        restore_btn = QPushButton("Restore")
        restore_btn.clicked.connect(self._restore_backup)
        search_bar.addWidget(restore_btn)

        main_layout.addLayout(search_bar)

        # 3. Main Splitter: Memory Table (Left/Center) & Policy/Detail Panel (Right)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Memory Table
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["ID", "Title", "Category", "Importance", "Status", "Last Updated"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        splitter.addWidget(self.table)

        # Right Detail & Settings Side Panel
        side_panel = QWidget()
        side_layout = QVBoxLayout(side_panel)
        side_layout.setContentsMargins(8, 0, 8, 0)
        side_layout.setSpacing(10)

        # Selected Record Actions Card
        actions_group = QGroupBox("Selected Memory Actions")
        ag_layout = QVBoxLayout(actions_group)
        ag_layout.setSpacing(6)

        self.edit_btn = QPushButton("Edit Record")
        self.edit_btn.setEnabled(False)
        self.edit_btn.clicked.connect(self._open_edit_dialog)
        ag_layout.addWidget(self.edit_btn)

        self.history_btn = QPushButton("View Version History")
        self.history_btn.setEnabled(False)
        self.history_btn.clicked.connect(self._view_history)
        ag_layout.addWidget(self.history_btn)

        self.archive_btn = QPushButton("Archive / Restore")
        self.archive_btn.setEnabled(False)
        self.archive_btn.clicked.connect(self._toggle_archive)
        ag_layout.addWidget(self.archive_btn)

        self.delete_btn = QPushButton("Delete Memory")
        self.delete_btn.setObjectName("dangerButton")
        self.delete_btn.setEnabled(False)
        self.delete_btn.clicked.connect(self._delete_selected)
        ag_layout.addWidget(self.delete_btn)

        side_layout.addWidget(actions_group)

        # Memory Engine Policy Card
        policy_group = QGroupBox("Memory Engine Policy & Settings")
        pg_layout = QFormLayout(policy_group)
        pg_layout.setSpacing(8)

        self.enable_check = QCheckBox("Enable Personal Memory")
        self.enable_check.setChecked(self.memory_manager.policy.enabled)
        pg_layout.addRow("", self.enable_check)

        self.capture_combo = QComboBox()
        self.capture_combo.addItem("Automatic Capture", CaptureMode.AUTOMATIC)
        self.capture_combo.addItem("Require Approval", CaptureMode.REQUIRE_APPROVAL)
        self.capture_combo.addItem("Explicit Save Only", CaptureMode.EXPLICIT_ONLY)
        self.capture_combo.addItem("Disabled", CaptureMode.DISABLED)
        idx = self.capture_combo.findData(self.memory_manager.policy.capture_mode)
        if idx >= 0:
            self.capture_combo.setCurrentIndex(idx)
        pg_layout.addRow("Capture Mode:", self.capture_combo)

        self.max_items_spin = QSpinBox()
        self.max_items_spin.setRange(1, 20)
        self.max_items_spin.setValue(self.memory_manager.policy.max_retrieval_items)
        pg_layout.addRow("Recall Limit:", self.max_items_spin)

        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setRange(0.05, 0.95)
        self.threshold_spin.setSingleStep(0.05)
        self.threshold_spin.setValue(self.memory_manager.policy.min_relevance_threshold)
        pg_layout.addRow("Min Relevance:", self.threshold_spin)

        self.sensitive_check = QCheckBox("Block Passwords & Secrets")
        self.sensitive_check.setChecked(self.memory_manager.policy.sensitive_filter_enabled)
        pg_layout.addRow("", self.sensitive_check)

        save_policy_btn = QPushButton("Save Memory Policy")
        save_policy_btn.setObjectName("primaryButton")
        save_policy_btn.clicked.connect(self._save_policy)
        pg_layout.addRow("", save_policy_btn)

        side_layout.addWidget(policy_group)
        side_layout.addStretch()

        side_panel.setMinimumWidth(260)
        side_panel.setMaximumWidth(320)
        splitter.addWidget(side_panel)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        main_layout.addWidget(splitter)

    def refresh_memories(self) -> None:
        """Fetch and populate memory records according to filters."""
        user_id = self.memory_manager.policy.active_user_id
        cat_filter = self.cat_filter.currentData()
        status_filter = self.status_filter.currentData()

        self._items_cache = self.memory_manager.repo.list_records(
            user_id=user_id,
            category=cat_filter,
            status=status_filter,
            limit=500,
        )

        self._populate_table(self._items_cache)
        self._update_metrics(user_id)

    def _populate_table(self, items: list[PersonalMemoryItem]) -> None:
        self.table.setRowCount(len(items))
        for row, it in enumerate(items):
            self.table.setItem(row, 0, QTableWidgetItem(it.id))
            self.table.setItem(row, 1, QTableWidgetItem(it.title))
            self.table.setItem(row, 2, QTableWidgetItem(MemoryCategory.display_name(it.category.value)))
            self.table.setItem(row, 3, QTableWidgetItem(it.importance.value.upper()))
            self.table.setItem(row, 4, QTableWidgetItem(it.status.value.capitalize()))
            self.table.setItem(row, 5, QTableWidgetItem(it.updated_at[:19].replace("T", " ")))

            # Tooltip previewing full content
            for col in range(6):
                self.table.item(row, col).setToolTip(f"Content: {it.content}\nConfidence: {it.confidence:.2f}")

        self._on_row_selected()

    def _update_metrics(self, user_id: str) -> None:
        stats = self.memory_manager.get_dashboard_stats(user_id)
        self.total_card.set_value(stats.total_memories)
        self.active_card.set_value(stats.active_memories)
        self.archived_card.set_value(stats.archived_memories)
        self.critical_card.set_value(stats.critical_or_high_memories)
        self.temporary_card.set_value(stats.temporary_memories)
        self.size_card.set_value(f"{stats.database_size_kb:.1f} KB")

    def _on_search_filter(self, text: str) -> None:
        query = text.strip().lower()
        if not query:
            self._populate_table(self._items_cache)
            return
        filtered = [
            it for it in self._items_cache
            if query in it.title.lower() or query in it.content.lower() or query in it.category.value.lower()
        ]
        self._populate_table(filtered)

    def _on_row_selected(self) -> None:
        selected_rows = self.table.selectionModel().selectedRows()
        has_sel = len(selected_rows) > 0
        self.edit_btn.setEnabled(has_sel)
        self.history_btn.setEnabled(has_sel)
        self.archive_btn.setEnabled(has_sel)
        self.delete_btn.setEnabled(has_sel)

    def _get_selected_item(self) -> Optional[PersonalMemoryItem]:
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        row = selected_rows[0].row()
        mem_id = self.table.item(row, 0).text()
        user_id = self.memory_manager.policy.active_user_id
        return self.memory_manager.repo.get(mem_id, user_id)

    def _open_add_dialog(self) -> None:
        dlg = AddEditMemoryDialog(parent=self)
        if dlg.exec():
            data = dlg.get_data()
            if not data["title"] or not data["content"]:
                QMessageBox.warning(self, "Invalid Input", "Title and content are required.")
                return
            user_id = self.memory_manager.policy.active_user_id
            self.memory_manager.create_memory(
                user_id=user_id,
                category=data["category"],
                title=data["title"],
                content=data["content"],
                importance=data["importance"],
                privacy_level=data["privacy_level"],
            )
            self.refresh_memories()
            self.memories_changed.emit()

    def _open_edit_dialog(self) -> None:
        item = self._get_selected_item()
        if not item:
            return
        dlg = AddEditMemoryDialog(memory_item=item, parent=self)
        if dlg.exec():
            data = dlg.get_data()
            user_id = self.memory_manager.policy.active_user_id
            self.memory_manager.update_memory(
                memory_id=item.id,
                user_id=user_id,
                title=data["title"],
                content=data["content"],
                category=data["category"],
                importance=data["importance"],
                change_reason="User manual modification via UI",
            )
            self.refresh_memories()
            self.memories_changed.emit()

    def _view_history(self) -> None:
        item = self._get_selected_item()
        if not item:
            return
        history = self.memory_manager.get_memory_history(item.id)
        if not history:
            QMessageBox.information(
                self, "Version History", f"Memory '{item.title}' is currently at initial version (v1) with no changes."
            )
            return
        dlg = MemoryHistoryDialog(memory_title=item.title, history=history, parent=self)
        dlg.exec()

    def _toggle_archive(self) -> None:
        item = self._get_selected_item()
        if not item:
            return
        user_id = self.memory_manager.policy.active_user_id
        if item.status == MemoryStatus.ARCHIVED:
            self.memory_manager.restore_memory(item.id, user_id)
        else:
            self.memory_manager.archive_memory(item.id, user_id)
        self.refresh_memories()
        self.memories_changed.emit()

    def _delete_selected(self) -> None:
        item = self._get_selected_item()
        if not item:
            return
        reply = QMessageBox.question(
            self,
            "Delete Memory",
            f"Are you sure you want to delete memory '{item.title}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            user_id = self.memory_manager.policy.active_user_id
            self.memory_manager.delete_memory(item.id, user_id, permanent=False)
            self.refresh_memories()
            self.memories_changed.emit()

    def _save_policy(self) -> None:
        policy = self.memory_manager.policy
        policy.enabled = self.enable_check.isChecked()
        policy.capture_mode = self.capture_combo.currentData()
        policy.max_retrieval_items = self.max_items_spin.value()
        policy.min_relevance_threshold = self.threshold_spin.value()
        policy.sensitive_filter_enabled = self.sensitive_check.isChecked()

        save_memory_policy(policy)
        QMessageBox.information(self, "Policy Saved", "Personal Memory policy saved successfully.")

    def _export_memories(self) -> None:
        user_id = self.memory_manager.policy.active_user_id
        file_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Personal Memories",
            f"personal_memory_{user_id}.json",
            "JSON Files (*.json);;CSV Files (*.csv)",
        )
        if file_path:
            fmt = "csv" if file_path.endswith(".csv") else "json"
            dest = self.memory_manager.export_memories(user_id=user_id, format_type=fmt, dest_path=file_path)
            QMessageBox.information(self, "Export Complete", f"Exported memories to:\n{dest}")

    def _create_backup(self) -> None:
        user_id = self.memory_manager.policy.active_user_id
        dest = self.memory_manager.backup(user_id=user_id)
        QMessageBox.information(self, "Backup Created", f"Timestamped memory backup saved to:\n{dest}")

    def _restore_backup(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Restore Memory Backup", "", "JSON Files (*.json);;All Files (*)"
        )
        if file_path:
            user_id = self.memory_manager.policy.active_user_id
            try:
                result = self.memory_manager.restore(file_path, target_user_id=user_id)
                QMessageBox.information(
                    self,
                    "Restoration Complete",
                    f"Successfully restored {result.get('restored_records', 0)} memory records.",
                )
                self.refresh_memories()
                self.memories_changed.emit()
            except Exception as e:
                QMessageBox.critical(self, "Restoration Error", f"Failed to restore backup:\n{str(e)}")
