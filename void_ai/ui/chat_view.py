"""Conversation interface with sidebar, message stream, and non-blocking background workers."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QClipboard, QFont, QGuiApplication, QIcon, QKeyEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from void_ai.core.engine import VoidEngine, get_engine
from void_ai.core.request_manager import CancellationToken
from void_ai.database.models import ConversationRecord, MessageRecord
from void_ai.diagnostics.logging_config import get_logger

logger = get_logger("ui.chat_view")


class StreamWorker(QThread):
    """Background worker executing AI generation off the main GUI thread."""
    chunk_received = Signal(str)
    turn_completed = Signal(object)  # MessageRecord
    error_occurred = Signal(str)

    def __init__(
        self,
        engine: VoidEngine,
        conversation_id: str,
        prompt: str,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.engine = engine
        self.conversation_id = conversation_id
        self.prompt = prompt
        self.cancellation_token = CancellationToken()

    def run(self) -> None:
        try:
            def on_chunk(text: str) -> None:
                self.chunk_received.emit(text)

            msg = self.engine.stream_message(
                conversation_id=self.conversation_id,
                prompt=self.prompt,
                chunk_callback=on_chunk,
                cancellation_token=self.cancellation_token,
            )
            self.turn_completed.emit(msg)
        except Exception as e:
            logger.error(f"Worker streaming error: {e}")
            self.error_occurred.emit(str(e))

    def cancel(self) -> None:
        self.cancellation_token.cancel()


class ChatInputEdit(QPlainTextEdit):
    """Custom text edit supporting Enter to send and Shift+Enter for newlines."""
    send_requested = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.send_requested.emit()
                event.accept()
        else:
            super().keyPressEvent(event)


class MessageCard(QFrame):
    """Visual card displaying a single message in the conversation stream."""

    def __init__(self, message: MessageRecord, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.message = message
        self._init_ui()

    def _init_ui(self) -> None:
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        is_user = self.message.role.lower() == "user"

        # Header: Sender, Model info, Timestamp
        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        sender_label = QLabel("USER" if is_user else "VOID AI")
        sender_font = QFont()
        sender_font.setBold(True)
        sender_label.setFont(sender_font)

        if is_user:
            self.setStyleSheet(
                "MessageCard { background-color: #172554; border: 1px solid #1E3A8A; border-radius: 8px; }"
            )
            sender_label.setStyleSheet("color: #60A5FA; font-weight: bold;")
        else:
            self.setStyleSheet(
                "MessageCard { background-color: #111827; border: 1px solid #1F2937; border-radius: 8px; }"
            )
            sender_label.setStyleSheet("color: #818CF8; font-weight: bold;")

        header_layout.addWidget(sender_label)

        if not is_user and self.message.provider:
            prov_pill = QLabel(f"[{self.message.provider} : {self.message.model or 'default'}]")
            prov_pill.setStyleSheet("color: #94A3B8; font-size: 11px;")
            header_layout.addWidget(prov_pill)

        header_layout.addStretch()

        time_str = self.message.created_at[:19].replace("T", " ")
        time_label = QLabel(time_str)
        time_label.setStyleSheet("color: #64748B; font-size: 11px;")
        header_layout.addWidget(time_label)

        # Copy button for Assistant messages
        if not is_user:
            copy_btn = QPushButton("Copy")
            copy_btn.setFixedSize(50, 24)
            copy_btn.setStyleSheet(
                "QPushButton { padding: 2px 6px; font-size: 11px; background-color: #1E293B; border: 1px solid #334155; }"
                "QPushButton:hover { background-color: #334155; }"
            )
            copy_btn.clicked.connect(self._copy_content)
            header_layout.addWidget(copy_btn)

        layout.addLayout(header_layout)

        # Content
        self.content_label = QLabel(self.message.content)
        self.content_label.setWordWrap(True)
        self.content_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.content_label.setStyleSheet("color: #F8FAFC; line-height: 1.4;")
        layout.addWidget(self.content_label)

    def append_text(self, text: str) -> None:
        current = self.content_label.text()
        self.content_label.setText(current + text)

    def _copy_content(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard:
            clipboard.setText(self.content_label.text())


class ChatView(QWidget):
    """Main conversational view combining conversation list and chat stream."""

    def __init__(self, engine: Optional[VoidEngine] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.engine = engine or get_engine()
        self.active_worker: Optional[StreamWorker] = None
        self.current_stream_card: Optional[MessageCard] = None
        self._last_user_prompt: str = ""
        self._init_ui()
        self.refresh_conversation_list()

    def _init_ui(self) -> None:
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(6)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # ----------------- Left Sidebar -----------------
        sidebar_widget = QWidget()
        sidebar_layout = QVBoxLayout(sidebar_widget)
        sidebar_layout.setContentsMargins(6, 6, 6, 6)
        sidebar_layout.setSpacing(8)

        new_chat_btn = QPushButton("+ New Conversation")
        new_chat_btn.setObjectName("primaryButton")
        new_chat_btn.clicked.connect(self.start_new_conversation)
        sidebar_layout.addWidget(new_chat_btn)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search conversations...")
        self.search_input.textChanged.connect(self._on_search_changed)
        sidebar_layout.addWidget(self.search_input)

        self.conv_list_widget = QListWidget()
        self.conv_list_widget.itemClicked.connect(self._on_conversation_selected)
        sidebar_layout.addWidget(self.conv_list_widget)

        # Sidebar conversation actions (Rename / Delete)
        action_layout = QHBoxLayout()
        rename_btn = QPushButton("Rename")
        rename_btn.clicked.connect(self._rename_selected_conversation)
        action_layout.addWidget(rename_btn)

        delete_btn = QPushButton("Delete")
        delete_btn.setObjectName("dangerButton")
        delete_btn.clicked.connect(self._delete_selected_conversation)
        action_layout.addWidget(delete_btn)

        sidebar_layout.addLayout(action_layout)

        sidebar_widget.setMinimumWidth(220)
        sidebar_widget.setMaximumWidth(320)
        splitter.addWidget(sidebar_widget)

        # ----------------- Main Chat Area -----------------
        chat_area_widget = QWidget()
        chat_area_layout = QVBoxLayout(chat_area_widget)
        chat_area_layout.setContentsMargins(6, 6, 6, 6)
        chat_area_layout.setSpacing(8)

        # Header Bar
        header_bar = QFrame()
        header_bar.setStyleSheet(
            "QFrame { background-color: #0F172A; border: 1px solid #1E293B; border-radius: 8px; padding: 6px; }"
        )
        hb_layout = QHBoxLayout(header_bar)
        hb_layout.setContentsMargins(8, 4, 8, 4)

        self.chat_title_label = QLabel("Select or start a conversation")
        self.chat_title_label.setStyleSheet("font-size: 15px; font-weight: bold; color: #F8FAFC;")
        hb_layout.addWidget(self.chat_title_label)

        hb_layout.addStretch()

        self.provider_pill = QLabel("Provider: Gemini")
        self.provider_pill.setStyleSheet(
            "background-color: #1E293B; color: #38BDF8; padding: 4px 10px; border-radius: 4px; border: 1px solid #334155; font-size: 11px;"
        )
        hb_layout.addWidget(self.provider_pill)

        self.retry_btn = QPushButton("Retry")
        self.retry_btn.setToolTip("Retry last response")
        self.retry_btn.clicked.connect(self.retry_last_response)
        hb_layout.addWidget(self.retry_btn)

        self.clear_btn = QPushButton("Clear Chat")
        self.clear_btn.setObjectName("dangerButton")
        self.clear_btn.clicked.connect(self.clear_active_chat)
        hb_layout.addWidget(self.clear_btn)

        chat_area_layout.addWidget(header_bar)

        # Scroll Area for Messages
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("QScrollArea { border: 1px solid #1E293B; border-radius: 8px; }")

        self.message_container = QWidget()
        self.message_layout = QVBoxLayout(self.message_container)
        self.message_layout.setContentsMargins(12, 12, 12, 12)
        self.message_layout.setSpacing(12)
        self.message_layout.addStretch()

        self.scroll_area.setWidget(self.message_container)
        chat_area_layout.addWidget(self.scroll_area)

        # Loading Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate spinner
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setVisible(False)
        chat_area_layout.addWidget(self.progress_bar)

        # Input Area
        input_container = QFrame()
        input_container.setStyleSheet(
            "QFrame { background-color: #0F172A; border: 1px solid #1E293B; border-radius: 8px; padding: 6px; }"
        )
        input_layout = QVBoxLayout(input_container)
        input_layout.setContentsMargins(6, 6, 6, 6)
        input_layout.setSpacing(6)

        self.input_edit = ChatInputEdit()
        self.input_edit.setPlaceholderText(
            "Ask VOID AI anything... (Press Enter to send, Shift+Enter for new line)"
        )
        self.input_edit.setFixedHeight(75)
        self.input_edit.send_requested.connect(self.send_current_message)
        input_layout.addWidget(self.input_edit)

        btn_row = QHBoxLayout()
        self.status_hint = QLabel("Ready")
        self.status_hint.setStyleSheet("color: #64748B; font-size: 11px;")
        btn_row.addWidget(self.status_hint)

        btn_row.addStretch()

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("dangerButton")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_streaming)
        btn_row.addWidget(self.stop_btn)

        self.send_btn = QPushButton("Send Message")
        self.send_btn.setObjectName("primaryButton")
        self.send_btn.clicked.connect(self.send_current_message)
        btn_row.addWidget(self.send_btn)

        input_layout.addLayout(btn_row)
        chat_area_layout.addWidget(input_container)

        splitter.addWidget(chat_area_widget)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)

        main_layout.addWidget(splitter)

    def refresh_conversation_list(self) -> None:
        """Reload conversation list from database."""
        self.conv_list_widget.clear()
        convs = self.engine.conversation_manager.list_conversations(limit=100)

        for c in convs:
            item = QListWidgetItem(c.title)
            item.setData(Qt.ItemDataRole.UserRole, c.id)
            item.setToolTip(f"Updated: {c.updated_at[:19].replace('T', ' ')}")
            self.conv_list_widget.addItem(item)

        # Re-select active conversation if valid
        active_id = self.engine.conversation_manager.active_conversation_id
        if active_id:
            for i in range(self.conv_list_widget.count()):
                it = self.conv_list_widget.item(i)
                if it.data(Qt.ItemDataRole.UserRole) == active_id:
                    self.conv_list_widget.setCurrentItem(it)
                    break
        elif self.conv_list_widget.count() > 0:
            first_item = self.conv_list_widget.item(0)
            self.conv_list_widget.setCurrentItem(first_item)
            self._load_conversation(first_item.data(Qt.ItemDataRole.UserRole))

    def _on_search_changed(self, text: str) -> None:
        query = text.strip().lower()
        for i in range(self.conv_list_widget.count()):
            item = self.conv_list_widget.item(i)
            item.setHidden(query not in item.text().lower())

    def start_new_conversation(self) -> None:
        """Create a new conversation and switch to it."""
        conv = self.engine.create_conversation("New Conversation")
        self.refresh_conversation_list()
        self._load_conversation(conv.id)

    def _on_conversation_selected(self, item: QListWidgetItem) -> None:
        conv_id = item.data(Qt.ItemDataRole.UserRole)
        self._load_conversation(conv_id)

    def _load_conversation(self, conversation_id: str) -> None:
        self.engine.conversation_manager.set_active_conversation(conversation_id)
        conv = self.engine.conversation_manager.get_conversation(conversation_id)
        if not conv:
            return

        self.chat_title_label.setText(conv.title)
        self.provider_pill.setText(
            f"Provider: {self.engine.settings.active_provider.capitalize()} ({self.engine.settings.active_model})"
        )

        # Clear existing message widgets
        while self.message_layout.count() > 1:
            child = self.message_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        # Load messages
        messages = self.engine.conversation_manager.get_messages(conversation_id, limit=100)
        for msg in messages:
            card = MessageCard(msg)
            self.message_layout.insertWidget(self.message_layout.count() - 1, card)

        self._scroll_to_bottom()

    def send_current_message(self) -> None:
        """Dispatch user message to engine and display streaming response."""
        prompt = self.input_edit.toPlainText().strip()
        if not prompt:
            return

        active_id = self.engine.conversation_manager.active_conversation_id
        if not active_id:
            conv = self.engine.create_conversation("New Conversation")
            active_id = conv.id
            self.refresh_conversation_list()

        # Update title if it's the first message and currently "New Conversation"
        conv = self.engine.conversation_manager.get_conversation(active_id)
        if conv and conv.title == "New Conversation":
            auto_title = prompt[:30] + ("..." if len(prompt) > 30 else "")
            self.engine.conversation_manager.rename_conversation(active_id, auto_title)
            self.chat_title_label.setText(auto_title)
            self.refresh_conversation_list()

        self._last_user_prompt = prompt
        self.input_edit.clear()

        # Render User Message Card immediately
        temp_user_msg = MessageRecord(
            id="temp_user",
            conversation_id=active_id,
            role="user",
            content=prompt,
            created_at=datetime.utcnow().isoformat(),
        )
        user_card = MessageCard(temp_user_msg)
        self.message_layout.insertWidget(self.message_layout.count() - 1, user_card)

        # Prepare placeholder AI Card for streaming
        temp_ai_msg = MessageRecord(
            id="temp_ai",
            conversation_id=active_id,
            role="assistant",
            content="",
            created_at=datetime.utcnow().isoformat(),
            provider=self.engine.settings.active_provider,
            model=self.engine.settings.active_model,
        )
        self.current_stream_card = MessageCard(temp_ai_msg)
        self.message_layout.insertWidget(self.message_layout.count() - 1, self.current_stream_card)
        self._scroll_to_bottom()

        # Toggle UI state to processing
        self._set_processing_state(True)

        # Spawn background stream worker
        self.active_worker = StreamWorker(
            engine=self.engine,
            conversation_id=active_id,
            prompt=prompt,
            parent=self,
        )
        self.active_worker.chunk_received.connect(self._on_chunk_received)
        self.active_worker.turn_completed.connect(self._on_turn_completed)
        self.active_worker.error_occurred.connect(self._on_error_occurred)
        self.active_worker.start()

    def _on_chunk_received(self, text: str) -> None:
        if self.current_stream_card:
            self.current_stream_card.append_text(text)
            self._scroll_to_bottom()

    def _on_turn_completed(self, msg: MessageRecord) -> None:
        self._set_processing_state(False)
        self.active_worker = None
        self.current_stream_card = None
        self.status_hint.setText("Response completed.")
        self._scroll_to_bottom()

    def _on_error_occurred(self, err_msg: str) -> None:
        self._set_processing_state(False)
        if self.current_stream_card:
            self.current_stream_card.append_text(f"\n\n[Error: {err_msg}]")
        QMessageBox.critical(self, "AI Provider Error", f"Failed to generate response:\n{err_msg}")
        self.active_worker = None
        self.current_stream_card = None
        self.status_hint.setText("Error occurred.")

    def stop_streaming(self) -> None:
        if self.active_worker and self.active_worker.isRunning():
            self.active_worker.cancel()
            self.status_hint.setText("Stopped.")
            self._set_processing_state(False)

    def retry_last_response(self) -> None:
        """Retry the last prompt turn."""
        if self._last_user_prompt:
            self.input_edit.setPlainText(self._last_user_prompt)
            self.send_current_message()

    def clear_active_chat(self) -> None:
        active_id = self.engine.conversation_manager.active_conversation_id
        if not active_id:
            return
        reply = QMessageBox.question(
            self,
            "Clear Conversation",
            "Are you sure you want to clear all messages in this conversation?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.engine.conversation_manager.clear_conversation(active_id)
            self._load_conversation(active_id)

    def _rename_selected_conversation(self) -> None:
        active_id = self.engine.conversation_manager.active_conversation_id
        if not active_id:
            return
        current_title = self.chat_title_label.text()
        from PySide6.QtWidgets import QInputDialog
        new_title, ok = QInputDialog.getText(
            self, "Rename Conversation", "Enter new conversation title:", text=current_title
        )
        if ok and new_title.strip():
            self.engine.conversation_manager.rename_conversation(active_id, new_title.strip())
            self.chat_title_label.setText(new_title.strip())
            self.refresh_conversation_list()

    def _delete_selected_conversation(self) -> None:
        active_id = self.engine.conversation_manager.active_conversation_id
        if not active_id:
            return
        reply = QMessageBox.question(
            self,
            "Delete Conversation",
            "Delete this conversation and all its messages?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.engine.conversation_manager.delete_conversation(active_id)
            self.refresh_conversation_list()

    def _set_processing_state(self, processing: bool) -> None:
        self.send_btn.setEnabled(not processing)
        self.stop_btn.setEnabled(processing)
        self.progress_bar.setVisible(processing)
        self.status_hint.setText("Thinking & generating response..." if processing else "Ready")

    def _scroll_to_bottom(self) -> None:
        scrollbar = self.scroll_area.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
