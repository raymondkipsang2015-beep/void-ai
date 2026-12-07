"""Dialog windows for adding/editing memories and viewing version history."""

from __future__ import annotations

from typing import List, Optional
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from void_ai.memory.memory_models import (
    MemoryCategory,
    MemoryHistoryItem,
    MemoryImportance,
    PersonalMemoryItem,
    PrivacyLevel,
)


class AddEditMemoryDialog(QDialog):
    """Dialog for creating a new memory record or editing an existing one."""

    def __init__(
        self,
        memory_item: Optional[PersonalMemoryItem] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.memory_item = memory_item
        self.setWindowTitle("Edit Memory Record" if memory_item else "Create New Memory Record")
        self.resize(550, 420)
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        # Title
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Brief title or key concept...")
        if self.memory_item:
            self.title_input.setText(self.memory_item.title)
        form.addRow("Title:", self.title_input)

        # Category
        self.category_combo = QComboBox()
        for cat in MemoryCategory:
            self.category_combo.addItem(MemoryCategory.display_name(cat.value), cat)
        if self.memory_item:
            idx = self.category_combo.findData(self.memory_item.category)
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)
        form.addRow("Category:", self.category_combo)

        # Importance
        self.importance_combo = QComboBox()
        for imp in MemoryImportance:
            self.importance_combo.addItem(imp.value.capitalize(), imp)
        if self.memory_item:
            idx = self.importance_combo.findData(self.memory_item.importance)
            if idx >= 0:
                self.importance_combo.setCurrentIndex(idx)
        else:
            self.importance_combo.setCurrentIndex(2)  # Default: Normal
        form.addRow("Importance:", self.importance_combo)

        # Privacy
        self.privacy_combo = QComboBox()
        for priv in PrivacyLevel:
            self.privacy_combo.addItem(priv.value.capitalize(), priv)
        if self.memory_item:
            idx = self.privacy_combo.findData(self.memory_item.privacy_level)
            if idx >= 0:
                self.privacy_combo.setCurrentIndex(idx)
        form.addRow("Privacy Level:", self.privacy_combo)

        # Content
        self.content_input = QPlainTextEdit()
        self.content_input.setPlaceholderText("Detailed memory information...")
        if self.memory_item:
            self.content_input.setPlainText(self.memory_item.content)
        form.addRow("Memory Content:", self.content_input)

        layout.addLayout(form)

        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def get_data(self) -> dict:
        return {
            "title": self.title_input.text().strip(),
            "category": self.category_combo.currentData(),
            "importance": self.importance_combo.currentData(),
            "privacy_level": self.privacy_combo.currentData(),
            "content": self.content_input.toPlainText().strip(),
        }


class MemoryHistoryDialog(QDialog):
    """Dialog displaying version audit snapshots for a personal memory."""

    def __init__(
        self,
        memory_title: str,
        history: list[MemoryHistoryItem],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Version History — {memory_title}")
        self.resize(700, 350)
        self.history = history
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QLabel(f"Historical Audit Trail ({len(self.history)} previous versions)")
        header.setStyleSheet("font-size: 14px; font-weight: bold; color: #38BDF8;")
        layout.addWidget(header)

        self.table = QTableWidget(len(self.history), 5)
        self.table.setHorizontalHeaderLabels(["Ver", "Reason", "Content Snapshot", "Updated At", "Modified By"])
        self.table.horizontalHeader().setStretchLastSection(True)

        for row, h in enumerate(self.history):
            self.table.setItem(row, 0, QTableWidgetItem(f"v{h.version}"))
            self.table.setItem(row, 1, QTableWidgetItem(h.change_reason))
            self.table.setItem(row, 2, QTableWidgetItem(h.content))
            self.table.setItem(row, 3, QTableWidgetItem(h.updated_at[:19].replace("T", " ")))
            self.table.setItem(row, 4, QTableWidgetItem(h.modified_by))

        self.table.resizeColumnsToContents()
        layout.addWidget(self.table)

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)
