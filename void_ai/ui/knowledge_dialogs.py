"""Dialog windows for adding/editing general knowledge, document imports, version history, and conflict disputes."""

from __future__ import annotations

from typing import List, Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from void_ai.knowledge.knowledge_models import (
    CANONICAL_CATEGORY_DEFINITIONS,
    CanonicalCategory,
    KnowledgeConflictRecord,
    KnowledgeHistoryRecord,
    KnowledgeRecord,
    VerificationStatus,
)


class AddEditKnowledgeDialog(QDialog):
    """Dialog for creating a new general knowledge record or editing an existing one."""

    def __init__(
        self,
        knowledge_item: Optional[KnowledgeRecord] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.knowledge_item = knowledge_item
        self.setWindowTitle("Edit General Knowledge Record" if knowledge_item else "Add General Knowledge Fact")
        self.resize(600, 520)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        # Title
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("e.g. General Relativity, Periodic Table of Elements, Binary Search...")
        if self.knowledge_item:
            self.title_input.setText(self.knowledge_item.title)
        form.addRow("Title:", self.title_input)

        # Subject
        self.subject_input = QLineEdit()
        self.subject_input.setPlaceholderText("e.g. Astrophysics, Organic Chemistry, Algorithms...")
        if self.knowledge_item:
            self.subject_input.setText(self.knowledge_item.subject)
        form.addRow("Subject / Domain:", self.subject_input)

        # Category
        self.category_combo = QComboBox()
        for slug, name, _, _ in CANONICAL_CATEGORY_DEFINITIONS:
            self.category_combo.addItem(name, slug)
        if self.knowledge_item:
            idx = self.category_combo.findData(self.knowledge_item.category)
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)
        form.addRow("Category:", self.category_combo)

        # Subcategory
        self.subcategory_input = QLineEdit()
        self.subcategory_input.setPlaceholderText("Optional subcategory...")
        if self.knowledge_item:
            self.subcategory_input.setText(self.knowledge_item.subcategory)
        form.addRow("Subcategory:", self.subcategory_input)

        # Source
        self.source_input = QLineEdit()
        self.source_input.setPlaceholderText("Source citation (e.g. NASA, Stanford Encyclopedia, ISO standard)...")
        if self.knowledge_item:
            self.source_input.setText(self.knowledge_item.source)
        else:
            self.source_input.setText("Curated")
        form.addRow("Source:", self.source_input)

        # Source URL
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://...")
        if self.knowledge_item:
            self.url_input.setText(self.knowledge_item.source_url)
        form.addRow("Source URL:", self.url_input)

        # Keywords (comma-separated)
        self.keywords_input = QLineEdit()
        self.keywords_input.setPlaceholderText("keyword1, keyword2, keyword3...")
        if self.knowledge_item and self.knowledge_item.keywords:
            self.keywords_input.setText(", ".join(self.knowledge_item.keywords))
        form.addRow("Keywords:", self.keywords_input)

        # Verification Status
        self.status_combo = QComboBox()
        for st in VerificationStatus:
            self.status_combo.addItem(st.value.capitalize(), st.value)
        if self.knowledge_item:
            curr_val = (
                self.knowledge_item.verification_status.value
                if hasattr(self.knowledge_item.verification_status, "value")
                else str(self.knowledge_item.verification_status)
            )
            idx = self.status_combo.findData(curr_val)
            if idx >= 0:
                self.status_combo.setCurrentIndex(idx)
        else:
            idx = self.status_combo.findData("unverified")
            if idx >= 0:
                self.status_combo.setCurrentIndex(idx)
        form.addRow("Verification Status:", self.status_combo)

        # Confidence & Importance row
        slider_layout = QHBoxLayout()
        self.conf_slider = QSlider(Qt.Orientation.Horizontal)
        self.conf_slider.setRange(10, 100)
        self.conf_slider.setValue(int((self.knowledge_item.confidence if self.knowledge_item else 0.8) * 100))
        self.conf_label = QLabel(f"{self.conf_slider.value()}%")
        self.conf_slider.valueChanged.connect(lambda v: self.conf_label.setText(f"{v}%"))
        slider_layout.addWidget(self.conf_slider)
        slider_layout.addWidget(self.conf_label)
        form.addRow("Confidence Level:", slider_layout)

        self.importance_spin = QSpinBox()
        self.importance_spin.setRange(1, 5)
        self.importance_spin.setValue(self.knowledge_item.importance if self.knowledge_item else 3)
        form.addRow("Importance (1-5):", self.importance_spin)

        # Content
        self.content_input = QPlainTextEdit()
        self.content_input.setPlaceholderText("Enter comprehensive, reusable factual knowledge...")
        if self.knowledge_item:
            self.content_input.setPlainText(self.knowledge_item.content)
        form.addRow("Fact Content:", self.content_input)

        layout.addLayout(form)

        # Button Box
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate_and_accept(self) -> None:
        title = self.title_input.text().strip()
        content = self.content_input.toPlainText().strip()
        subject = self.subject_input.text().strip()
        source = self.source_input.text().strip()

        if not title:
            QMessageBox.warning(self, "Validation Error", "Title is required.")
            return
        if not content:
            QMessageBox.warning(self, "Validation Error", "Content is required.")
            return
        if not subject:
            QMessageBox.warning(self, "Validation Error", "Subject / Domain is required.")
            return
        if not source:
            QMessageBox.warning(self, "Validation Error", "Source citation is required.")
            return

        self.accept()

    def get_data(self) -> dict[str, any]:
        """Return structured form inputs."""
        keywords_raw = self.keywords_input.text().strip()
        keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()]

        return {
            "title": self.title_input.text().strip(),
            "subject": self.subject_input.text().strip(),
            "category": self.category_combo.currentData(),
            "subcategory": self.subcategory_input.text().strip(),
            "source": self.source_input.text().strip(),
            "source_url": self.url_input.text().strip(),
            "keywords": keywords,
            "verification_status": self.status_combo.currentData(),
            "confidence": self.conf_slider.value() / 100.0,
            "importance": self.importance_spin.value(),
            "content": self.content_input.toPlainText().strip(),
        }


class ImportKnowledgeDialog(QDialog):
    """Dialog for importing structured text or documents into general knowledge."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Import General Knowledge Document / Text")
        self.resize(650, 480)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        desc = QLabel(
            "Paste educational text, technical documentation, or encyclopedic articles. "
            "VOID AI will extract facts, infer categories, extract keywords, and prepare records for verification."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #94A3B8; font-size: 13px;")
        layout.addWidget(desc)

        form = QFormLayout()
        self.subject_input = QLineEdit()
        self.subject_input.setPlaceholderText("Default subject (e.g. Physics, History, Algorithms)...")
        form.addRow("Subject / Topic:", self.subject_input)

        self.source_input = QLineEdit()
        self.source_input.setText("Imported Document")
        form.addRow("Source Citation:", self.source_input)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://...")
        form.addRow("Source URL:", self.url_input)

        self.text_input = QPlainTextEdit()
        self.text_input.setPlaceholderText("Paste text content here (markdown or plain text)...")
        form.addRow("Document Text:", self.text_input)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate_and_accept(self) -> None:
        text = self.text_input.toPlainText().strip()
        if len(text) < 20:
            QMessageBox.warning(self, "Input Error", "Please provide at least 20 characters of text to import.")
            return
        self.accept()

    def get_data(self) -> dict[str, str]:
        return {
            "text": self.text_input.toPlainText().strip(),
            "subject": self.subject_input.text().strip() or "General",
            "source": self.source_input.text().strip() or "Imported Document",
            "source_url": self.url_input.text().strip(),
        }


class KnowledgeHistoryDialog(QDialog):
    """Dialog displaying version history revisions of a knowledge record."""

    def __init__(
        self,
        record_title: str,
        history: list[KnowledgeHistoryRecord],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Audit History — {record_title}")
        self.resize(720, 420)
        self.history = history
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        title_lbl = QLabel(f"Version History ({len(self.history)} previous versions)")
        title_lbl.setStyleSheet("font-size: 14px; font-weight: bold; color: #F8FAFC;")
        layout.addWidget(title_lbl)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "Version", "Status", "Change Summary", "Changed By", "Timestamp", "Historical Content"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setRowCount(len(self.history))

        for row, h in enumerate(self.history):
            self.table.setItem(row, 0, QTableWidgetItem(f"v{h.version}"))
            self.table.setItem(row, 1, QTableWidgetItem(h.verification_status))
            self.table.setItem(row, 2, QTableWidgetItem(h.change_summary))
            self.table.setItem(row, 3, QTableWidgetItem(h.changed_by))
            self.table.setItem(row, 4, QTableWidgetItem(h.changed_at[:19].replace("T", " ")))
            self.table.setItem(row, 5, QTableWidgetItem(h.content[:80] + ("..." if len(h.content) > 80 else "")))

        layout.addWidget(self.table)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)


class ConflictDialog(QDialog):
    """Dialog for viewing and resolving factual disputes on a record."""

    def __init__(
        self,
        record_title: str,
        conflicts: list[KnowledgeConflictRecord],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Factual Conflicts — {record_title}")
        self.resize(700, 380)
        self.conflicts = conflicts
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        info = QLabel(
            "The following conflicting claims from separate sources have been recorded. "
            "Neither source is silently discarded."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #F87171; font-weight: 500;")
        layout.addWidget(info)

        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["Status", "Conflicting Claim", "Source A", "Source B", "Recorded At"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setRowCount(len(self.conflicts))

        for row, c in enumerate(self.conflicts):
            self.table.setItem(row, 0, QTableWidgetItem(c.status.upper()))
            self.table.setItem(row, 1, QTableWidgetItem(c.conflicting_claim))
            self.table.setItem(row, 2, QTableWidgetItem(c.source_a))
            self.table.setItem(row, 3, QTableWidgetItem(c.source_b))
            self.table.setItem(row, 4, QTableWidgetItem(c.created_at[:19].replace("T", " ")))

        layout.addWidget(self.table)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)
