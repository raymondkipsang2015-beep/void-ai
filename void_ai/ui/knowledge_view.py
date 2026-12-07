"""Dedicated General Knowledge Management UI view for VOID AI.

Provides full CRUD, FTS5 search, category browsing, source inspection,
verification workflows, dispute tracking, document imports, exports, and backups.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from void_ai.diagnostics.logging_config import get_logger
from void_ai.ui.knowledge_dialogs import (
    AddEditKnowledgeDialog,
    ConflictDialog,
    ImportKnowledgeDialog,
    KnowledgeHistoryDialog,
)
from void_ai.knowledge.knowledge_manager import KnowledgeManager, get_knowledge_manager
from void_ai.knowledge.knowledge_models import (
    CANONICAL_CATEGORY_DEFINITIONS,
    KnowledgeRecord,
    VerificationStatus,
)

logger = get_logger("ui.knowledge_view")


class KnowledgeView(QWidget):
    """General Knowledge Engine management interface for VOID AI."""

    def __init__(
        self,
        knowledge_manager: Optional[KnowledgeManager] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.km = knowledge_manager or get_knowledge_manager()
        self.selected_record: Optional[KnowledgeRecord] = None
        self._records_cache: list[KnowledgeRecord] = []

        self._init_ui()
        self.refresh_all()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # 1. Header & Metric Cards
        self._build_header_and_metrics(main_layout)

        # 2. Filter & Search Controls
        self._build_filter_bar(main_layout)

        # 3. Main Splitter (Left: Records Table | Right: Record Inspector)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self._build_records_table(left_layout)
        splitter.addWidget(left_widget)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self._build_inspector_panel(right_layout)
        splitter.addWidget(right_widget)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        main_layout.addWidget(splitter, stretch=1)

        # 4. Action Toolbar
        self._build_action_toolbar(main_layout)

    def _build_header_and_metrics(self, parent_layout: QVBoxLayout) -> None:
        top_row = QHBoxLayout()

        title_box = QVBoxLayout()
        title_lbl = QLabel("General Knowledge Engine (Memory System B)")
        title_lbl.setStyleSheet("font-size: 17px; font-weight: bold; color: #F8FAFC;")
        subtitle_lbl = QLabel(
            "Persistent, reusable domain knowledge decoupled from personal memory and external AI models."
        )
        subtitle_lbl.setStyleSheet("font-size: 12px; color: #94A3B8;")
        title_box.addWidget(title_lbl)
        title_box.addWidget(subtitle_lbl)
        top_row.addLayout(title_box)

        top_row.addStretch()

        # Metric Cards
        self.kpi_total = self._create_kpi_card("Total Facts", "0", "#38BDF8")
        self.kpi_verified = self._create_kpi_card("Verified", "0", "#10B981")
        self.kpi_unverified = self._create_kpi_card("Unverified", "0", "#F59E0B")
        self.kpi_disputed = self._create_kpi_card("Disputed", "0", "#EF4444")
        self.kpi_categories = self._create_kpi_card("Categories", "15", "#818CF8")

        for card in [self.kpi_total, self.kpi_verified, self.kpi_unverified, self.kpi_disputed, self.kpi_categories]:
            top_row.addWidget(card)

        parent_layout.addLayout(top_row)

    def _create_kpi_card(self, label: str, value: str, color: str) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            f"background-color: #0F172A; border: 1px solid #1E293B; border-radius: 8px; padding: 6px 12px;"
        )
        layout = QVBoxLayout(card)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        val_lbl = QLabel(value)
        val_lbl.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {color};")
        val_lbl.setObjectName("kpi_value")

        txt_lbl = QLabel(label)
        txt_lbl.setStyleSheet("font-size: 11px; color: #94A3B8; text-transform: uppercase;")

        layout.addWidget(val_lbl)
        layout.addWidget(txt_lbl)
        return card

    def _build_filter_bar(self, parent_layout: QVBoxLayout) -> None:
        bar = QHBoxLayout()
        bar.setSpacing(10)

        # Search Query Input
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search knowledge (keywords or FTS5 full-text)...")
        self.search_input.setStyleSheet("background-color: #0F172A; padding: 6px 10px; border-radius: 6px;")
        self.search_input.returnPressed.connect(self.on_search)
        bar.addWidget(self.search_input, stretch=2)

        # Category Dropdown
        self.category_filter = QComboBox()
        self.category_filter.addItem("All Categories", "all")
        for slug, name, _, _ in CANONICAL_CATEGORY_DEFINITIONS:
            self.category_filter.addItem(name, slug)
        self.category_filter.currentIndexChanged.connect(self.on_filter_changed)
        bar.addWidget(self.category_filter)

        # Verification Status Dropdown
        self.status_filter = QComboBox()
        self.status_filter.addItem("All Statuses", "all")
        for st in VerificationStatus:
            self.status_filter.addItem(st.value.capitalize(), st.value)
        self.status_filter.currentIndexChanged.connect(self.on_filter_changed)
        bar.addWidget(self.status_filter)

        # Search & Reset buttons
        search_btn = QPushButton("Search")
        search_btn.setStyleSheet("background-color: #4F46E5; color: white; padding: 6px 14px; font-weight: 500;")
        search_btn.clicked.connect(self.on_search)
        bar.addWidget(search_btn)

        reset_btn = QPushButton("Reset")
        reset_btn.setStyleSheet("background-color: #334155; color: #E2E8F0; padding: 6px 12px;")
        reset_btn.clicked.connect(self.on_reset_filters)
        bar.addWidget(reset_btn)

        parent_layout.addLayout(bar)

    def _build_records_table(self, parent_layout: QVBoxLayout) -> None:
        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "Title", "Category", "Subject", "Status", "Confidence", "Ver", "Source", "Updated"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.itemSelectionChanged.connect(self._on_table_selection_changed)

        parent_layout.addWidget(self.table)

    def _build_inspector_panel(self, parent_layout: QVBoxLayout) -> None:
        panel = QFrame()
        panel.setStyleSheet("background-color: #0F172A; border: 1px solid #1E293B; border-radius: 8px; padding: 12px;")
        layout = QVBoxLayout(panel)
        layout.setSpacing(8)

        # Inspector Title & Category
        self.insp_title = QLabel("Select a record to inspect details")
        self.insp_title.setWordWrap(True)
        self.insp_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #F8FAFC;")
        layout.addWidget(self.insp_title)

        meta_row = QHBoxLayout()
        self.insp_category_badge = QLabel("CATEGORY")
        self.insp_category_badge.setStyleSheet(
            "background-color: #1E293B; color: #38BDF8; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: bold;"
        )
        self.insp_status_badge = QLabel("STATUS")
        self.insp_status_badge.setStyleSheet(
            "background-color: #1E293B; color: #F59E0B; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: bold;"
        )
        meta_row.addWidget(self.insp_category_badge)
        meta_row.addWidget(self.insp_status_badge)
        meta_row.addStretch()
        layout.addLayout(meta_row)

        # Quick Verification Buttons
        action_row = QHBoxLayout()
        self.btn_verify_quick = QPushButton("✓ Verify / Approve")
        self.btn_verify_quick.setStyleSheet("background-color: #059669; color: white; padding: 4px 10px; font-size: 11px;")
        self.btn_verify_quick.clicked.connect(self.on_verify_record)
        action_row.addWidget(self.btn_verify_quick)

        self.btn_dispute_quick = QPushButton("⚠ Mark Disputed")
        self.btn_dispute_quick.setStyleSheet("background-color: #DC2626; color: white; padding: 4px 10px; font-size: 11px;")
        self.btn_dispute_quick.clicked.connect(self.on_dispute_record)
        action_row.addWidget(self.btn_dispute_quick)

        self.btn_outdated_quick = QPushButton("Mark Outdated")
        self.btn_outdated_quick.setStyleSheet("background-color: #475569; color: #CBD5E1; padding: 4px 10px; font-size: 11px;")
        self.btn_outdated_quick.clicked.connect(self.on_mark_outdated)
        action_row.addWidget(self.btn_outdated_quick)

        layout.addLayout(action_row)

        # Provenance & Source
        self.insp_source = QLabel("Source: —")
        self.insp_source.setStyleSheet("color: #94A3B8; font-size: 12px;")
        layout.addWidget(self.insp_source)

        # Content View
        self.insp_content = QPlainTextEdit()
        self.insp_content.setReadOnly(True)
        self.insp_content.setStyleSheet("background-color: #0B0F19; border: 1px solid #1E293B; color: #E2E8F0; font-size: 13px;")
        layout.addWidget(self.insp_content, stretch=1)

        # Keywords & Related Links
        self.insp_keywords = QLabel("Keywords: —")
        self.insp_keywords.setStyleSheet("color: #64748B; font-size: 11px;")
        layout.addWidget(self.insp_keywords)

        self.insp_meta = QLabel("ID: — | Version: — | Confidence: —")
        self.insp_meta.setStyleSheet("color: #64748B; font-size: 11px;")
        layout.addWidget(self.insp_meta)

        parent_layout.addWidget(panel)

    def _build_action_toolbar(self, parent_layout: QVBoxLayout) -> None:
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        # Add & Import
        btn_add = QPushButton("+ Add Knowledge")
        btn_add.setStyleSheet("background-color: #4F46E5; color: white; padding: 6px 12px; font-weight: bold;")
        btn_add.clicked.connect(self.on_add_knowledge)
        toolbar.addWidget(btn_add)

        btn_import = QPushButton("Import Document")
        btn_import.setStyleSheet("background-color: #0284C7; color: white; padding: 6px 12px;")
        btn_import.clicked.connect(self.on_import_document)
        toolbar.addWidget(btn_import)

        btn_edit = QPushButton("Edit Record")
        btn_edit.setStyleSheet("background-color: #334155; color: #F1F5F9; padding: 6px 12px;")
        btn_edit.clicked.connect(self.on_edit_record)
        toolbar.addWidget(btn_edit)

        btn_del = QPushButton("Delete")
        btn_del.setStyleSheet("background-color: #991B1B; color: white; padding: 6px 12px;")
        btn_del.clicked.connect(self.on_delete_record)
        toolbar.addWidget(btn_del)

        toolbar.addSpacing(12)

        btn_history = QPushButton("Version History")
        btn_history.setStyleSheet("background-color: #334155; color: #F1F5F9; padding: 6px 12px;")
        btn_history.clicked.connect(self.on_view_history)
        toolbar.addWidget(btn_history)

        btn_conflicts = QPushButton("View Conflicts")
        btn_conflicts.setStyleSheet("background-color: #334155; color: #F1F5F9; padding: 6px 12px;")
        btn_conflicts.clicked.connect(self.on_view_conflicts)
        toolbar.addWidget(btn_conflicts)

        toolbar.addStretch()

        # Export & Backup
        btn_export_json = QPushButton("Export JSON")
        btn_export_json.setStyleSheet("background-color: #1E293B; color: #38BDF8; padding: 6px 10px;")
        btn_export_json.clicked.connect(self.on_export_json)
        toolbar.addWidget(btn_export_json)

        btn_export_csv = QPushButton("Export CSV")
        btn_export_csv.setStyleSheet("background-color: #1E293B; color: #38BDF8; padding: 6px 10px;")
        btn_export_csv.clicked.connect(self.on_export_csv)
        toolbar.addWidget(btn_export_csv)

        btn_backup = QPushButton("Backup DB")
        btn_backup.setStyleSheet("background-color: #1E293B; color: #10B981; padding: 6px 10px;")
        btn_backup.clicked.connect(self.on_backup_db)
        toolbar.addWidget(btn_backup)

        btn_restore = QPushButton("Restore DB")
        btn_restore.setStyleSheet("background-color: #1E293B; color: #F59E0B; padding: 6px 10px;")
        btn_restore.clicked.connect(self.on_restore_db)
        toolbar.addWidget(btn_restore)

        parent_layout.addLayout(toolbar)

    # -------------------------------------------------------------------------
    # DATA LOADING & REFRESH
    # -------------------------------------------------------------------------

    def refresh_all(self) -> None:
        """Reload records from database and update KPI cards."""
        self.on_search()
        self._update_kpi_cards()

    def _update_kpi_cards(self) -> None:
        stats = self.km.get_stats()
        self.kpi_total.findChild(QLabel, "kpi_value").setText(str(stats.total_records))
        self.kpi_verified.findChild(QLabel, "kpi_value").setText(str(stats.verified_count))
        self.kpi_unverified.findChild(QLabel, "kpi_value").setText(str(stats.unverified_count))
        self.kpi_disputed.findChild(QLabel, "kpi_value").setText(str(stats.disputed_count))
        self.kpi_categories.findChild(QLabel, "kpi_value").setText(str(stats.categories_count))

    def on_filter_changed(self) -> None:
        self.on_search()

    def on_reset_filters(self) -> None:
        self.search_input.clear()
        self.category_filter.setCurrentIndex(0)
        self.status_filter.setCurrentIndex(0)
        self.on_search()

    def on_search(self) -> None:
        query = self.search_input.text().strip()
        cat = self.category_filter.currentData()
        stat = self.status_filter.currentData()

        if query:
            # Full-Text / Keyword ranked search
            search_results = self.km.retrieve_relevant_knowledge(
                query=query,
                category=cat,
                verification_status=stat,
                limit=100,
            )
            records = [r.record for r in search_results]
        else:
            records, _ = self.km.list_records(
                category=cat,
                verification_status=stat,
                limit=150,
            )

        self._records_cache = records
        self._populate_table(records)

    def _populate_table(self, records: list[KnowledgeRecord]) -> None:
        self.table.setRowCount(len(records))
        for row, rec in enumerate(records):
            # Title
            item_title = QTableWidgetItem(rec.title)
            item_title.setData(Qt.ItemDataRole.UserRole, rec.id)
            self.table.setItem(row, 0, item_title)

            # Category
            self.table.setItem(row, 1, QTableWidgetItem(rec.category))

            # Subject
            self.table.setItem(row, 2, QTableWidgetItem(rec.subject))

            # Status with color
            status_val = (
                rec.verification_status.value
                if hasattr(rec.verification_status, "value")
                else str(rec.verification_status)
            )
            status_item = QTableWidgetItem(status_val.upper())
            if status_val == "verified":
                status_item.setForeground(Qt.GlobalColor.green)
            elif status_val == "disputed":
                status_item.setForeground(Qt.GlobalColor.red)
            elif status_val == "unverified":
                status_item.setForeground(Qt.GlobalColor.yellow)
            self.table.setItem(row, 3, status_item)

            # Confidence
            self.table.setItem(row, 4, QTableWidgetItem(f"{rec.confidence:.2f}"))

            # Version
            self.table.setItem(row, 5, QTableWidgetItem(f"v{rec.version}"))

            # Source
            self.table.setItem(row, 6, QTableWidgetItem(rec.source))

            # Updated
            self.table.setItem(row, 7, QTableWidgetItem(rec.updated_at[:10]))

        if records:
            self.table.selectRow(0)
        else:
            self._clear_inspector()

    def _on_table_selection_changed(self) -> None:
        selected_rows = self.table.selectedItems()
        if not selected_rows:
            self._clear_inspector()
            return

        row = selected_rows[0].row()
        item_title = self.table.item(row, 0)
        if not item_title:
            return

        record_id = item_title.data(Qt.ItemDataRole.UserRole)
        rec = next((r for r in self._records_cache if r.id == record_id), None)
        if not rec:
            rec = self.km.get_record(record_id)

        self.selected_record = rec
        self._update_inspector(rec)

    def _update_inspector(self, rec: Optional[KnowledgeRecord]) -> None:
        if not rec:
            self._clear_inspector()
            return

        self.insp_title.setText(rec.title)
        self.insp_category_badge.setText(rec.category.upper())

        status_val = (
            rec.verification_status.value
            if hasattr(rec.verification_status, "value")
            else str(rec.verification_status)
        )
        self.insp_status_badge.setText(status_val.upper())
        if status_val == "verified":
            self.insp_status_badge.setStyleSheet("background-color: #065F46; color: #10B981; padding: 3px 8px; border-radius: 4px; font-weight: bold;")
        elif status_val == "disputed":
            self.insp_status_badge.setStyleSheet("background-color: #7F1D1D; color: #EF4444; padding: 3px 8px; border-radius: 4px; font-weight: bold;")
        else:
            self.insp_status_badge.setStyleSheet("background-color: #78350F; color: #F59E0B; padding: 3px 8px; border-radius: 4px; font-weight: bold;")

        source_info = f"Source: {rec.source}"
        if rec.source_url:
            source_info += f" ({rec.source_url})"
        self.insp_source.setText(source_info)

        self.insp_content.setPlainText(rec.content)
        self.insp_keywords.setText(f"Keywords: {', '.join(rec.keywords) if rec.keywords else 'None'}")
        self.insp_meta.setText(
            f"ID: {rec.id} | Subject: {rec.subject} | Version: v{rec.version} | Confidence: {rec.confidence:.2f} | Importance: {rec.importance}/5"
        )

    def _clear_inspector(self) -> None:
        self.selected_record = None
        self.insp_title.setText("Select a record to inspect details")
        self.insp_category_badge.setText("CATEGORY")
        self.insp_status_badge.setText("STATUS")
        self.insp_source.setText("Source: —")
        self.insp_content.clear()
        self.insp_keywords.setText("Keywords: —")
        self.insp_meta.setText("ID: — | Version: — | Confidence: —")

    # -------------------------------------------------------------------------
    # USER ACTIONS
    # -------------------------------------------------------------------------

    def on_add_knowledge(self) -> None:
        dlg = AddEditKnowledgeDialog(parent=self)
        if dlg.exec():
            data = dlg.get_data()
            try:
                rec = self.km.add_knowledge(
                    title=data["title"],
                    content=data["content"],
                    subject=data["subject"],
                    category=data["category"],
                    subcategory=data["subcategory"],
                    source=data["source"],
                    source_url=data["source_url"],
                    keywords=data["keywords"],
                    verified=(data["verification_status"] == "verified"),
                    confidence=data["confidence"],
                    importance=data["importance"],
                )
                QMessageBox.information(self, "Success", f"Knowledge record '{rec.title}' added successfully!")
                self.refresh_all()
            except Exception as e:
                QMessageBox.critical(self, "Error Adding Knowledge", str(e))

    def on_import_document(self) -> None:
        dlg = ImportKnowledgeDialog(parent=self)
        if dlg.exec():
            data = dlg.get_data()
            try:
                imported = self.km.import_text_document(
                    text_content=data["text"],
                    source=data["source"],
                    source_url=data["source_url"],
                    default_subject=data["subject"],
                )
                QMessageBox.information(
                    self, "Import Complete", f"Successfully extracted and imported {len(imported)} knowledge facts."
                )
                self.refresh_all()
            except Exception as e:
                QMessageBox.critical(self, "Import Failed", str(e))

    def on_edit_record(self) -> None:
        if not self.selected_record:
            QMessageBox.warning(self, "Selection Required", "Please select a record from the table to edit.")
            return

        dlg = AddEditKnowledgeDialog(knowledge_item=self.selected_record, parent=self)
        if dlg.exec():
            data = dlg.get_data()
            try:
                self.selected_record.title = data["title"]
                self.selected_record.content = data["content"]
                self.selected_record.subject = data["subject"]
                self.selected_record.category = data["category"]
                self.selected_record.subcategory = data["subcategory"]
                self.selected_record.source = data["source"]
                self.selected_record.source_url = data["source_url"]
                self.selected_record.keywords = data["keywords"]
                self.selected_record.verification_status = VerificationStatus(data["verification_status"])
                self.selected_record.confidence = data["confidence"]
                self.selected_record.importance = data["importance"]

                updated = self.km.update_record(self.selected_record, change_summary="User edited record in UI")
                QMessageBox.information(self, "Success", f"Record updated to version {updated.version}!")
                self.refresh_all()
            except Exception as e:
                QMessageBox.critical(self, "Update Error", str(e))

    def on_delete_record(self) -> None:
        if not self.selected_record:
            QMessageBox.warning(self, "Selection Required", "Please select a record from the table to delete.")
            return

        confirm = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Are you sure you want to delete knowledge record '{self.selected_record.title}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.km.delete_record(self.selected_record.id, hard_delete=False)
            self.refresh_all()

    def on_verify_record(self) -> None:
        if not self.selected_record:
            QMessageBox.warning(self, "Selection Required", "Please select a record to verify.")
            return

        try:
            self.km.verify_record(
                record_id=self.selected_record.id,
                confidence=0.98,
                notes="Verified by authorized user in VOID AI Desktop UI",
            )
            QMessageBox.information(self, "Verified", f"Record '{self.selected_record.title}' marked as VERIFIED.")
            self.refresh_all()
        except Exception as e:
            QMessageBox.critical(self, "Verification Failed", str(e))

    def on_dispute_record(self) -> None:
        if not self.selected_record:
            QMessageBox.warning(self, "Selection Required", "Please select a record to mark as disputed.")
            return

        dlg = AddEditKnowledgeDialog(parent=self)
        dlg.setWindowTitle("Record Conflicting Source & Claim")
        dlg.title_input.setText(self.selected_record.title)
        dlg.subject_input.setText(self.selected_record.subject)
        dlg.source_input.setPlaceholderText("Second conflicting source...")
        dlg.source_input.clear()
        dlg.content_input.setPlaceholderText("Enter the alternative or contradicting claim...")
        dlg.content_input.clear()

        if dlg.exec():
            data = dlg.get_data()
            try:
                self.km.dispute_record(
                    record_id=self.selected_record.id,
                    conflicting_claim=data["content"],
                    source_a=self.selected_record.source,
                    source_b=data["source"],
                    notes=f"Conflict marked via UI on {self.selected_record.title}",
                )
                QMessageBox.warning(
                    self,
                    "Dispute Logged",
                    f"Factual dispute logged for '{self.selected_record.title}'. "
                    f"Record is now marked DISPUTED without discarding either source.",
                )
                self.refresh_all()
            except Exception as e:
                QMessageBox.critical(self, "Dispute Error", str(e))

    def on_mark_outdated(self) -> None:
        if not self.selected_record:
            return
        self.km.mark_outdated(self.selected_record.id, reason="Marked outdated by user")
        self.refresh_all()

    def on_view_history(self) -> None:
        if not self.selected_record:
            QMessageBox.warning(self, "Selection Required", "Please select a record to view its history.")
            return

        history = self.km.get_history(self.selected_record.id)
        if not history:
            QMessageBox.information(
                self, "Version History", f"Record '{self.selected_record.title}' is on version 1 (no previous versions)."
            )
            return

        dlg = KnowledgeHistoryDialog(
            record_title=self.selected_record.title,
            history=history,
            parent=self,
        )
        dlg.exec()

    def on_view_conflicts(self) -> None:
        if not self.selected_record:
            QMessageBox.warning(self, "Selection Required", "Please select a record to view conflicts.")
            return

        conflicts = self.km.get_conflicts(self.selected_record.id)
        if not conflicts:
            QMessageBox.information(
                self, "No Conflicts", f"No disputes or conflicting claims recorded for '{self.selected_record.title}'."
            )
            return

        dlg = ConflictDialog(
            record_title=self.selected_record.title,
            conflicts=conflicts,
            parent=self,
        )
        dlg.exec()

    def on_export_json(self) -> None:
        save_path, _ = QFileDialog.getSaveFileName(
            self, "Export General Knowledge to JSON", "void_knowledge_export.json", "JSON Files (*.json)"
        )
        if save_path:
            out = self.km.export_json(Path(save_path))
            QMessageBox.information(self, "Export Complete", f"Knowledge exported to {out}")

    def on_export_csv(self) -> None:
        save_path, _ = QFileDialog.getSaveFileName(
            self, "Export General Knowledge to CSV", "void_knowledge_export.csv", "CSV Files (*.csv)"
        )
        if save_path:
            out = self.km.export_csv(Path(save_path))
            QMessageBox.information(self, "Export Complete", f"Knowledge exported to {out}")

    def on_backup_db(self) -> None:
        try:
            backup_file = self.km.backup_database()
            QMessageBox.information(
                self, "Backup Successful", f"Database backed up successfully to:\n{backup_file}"
            )
        except Exception as e:
            QMessageBox.critical(self, "Backup Error", str(e))

    def on_restore_db(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Knowledge Database Backup", "", "SQLite Databases (*.db *.sqlite)"
        )
        if file_path:
            confirm = QMessageBox.warning(
                self,
                "Confirm Database Restore",
                "Restoring from a backup will replace current general knowledge. "
                "Integrity will be verified prior to restoration. Proceed?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if confirm == QMessageBox.StandardButton.Yes:
                try:
                    self.km.restore_database(Path(file_path))
                    QMessageBox.information(self, "Restore Success", "Database restored and verified successfully!")
                    self.refresh_all()
                except Exception as e:
                    QMessageBox.critical(self, "Restore Failed", f"Failed to restore backup: {e}")
