"""Settings management view for providers, API keys, models, and application preferences."""

from __future__ import annotations

from typing import Optional
from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from void_ai.config.settings import AppSettings, get_settings, save_settings
from void_ai.diagnostics.logging_config import get_logger
from void_ai.providers.base import ProviderHealth
from void_ai.providers.provider_manager import ProviderManager, get_provider_manager
from void_ai.security.secrets import mask_secret, secrets

logger = get_logger("ui.settings_view")


class ConnectionTestWorker(QThread):
    """Background worker executing provider connectivity test off the GUI thread."""
    result_ready = Signal(object)  # ProviderHealth

    def __init__(self, provider_manager: ProviderManager, provider_name: str, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.provider_manager = provider_manager
        self.provider_name = provider_name

    def run(self) -> None:
        prov = self.provider_manager.get_provider(self.provider_name)
        if prov:
            health = prov.check_connection()
        else:
            health = ProviderHealth(
                provider_name=self.provider_name,
                is_healthy=False,
                model="unknown",
                status_message=f"Provider '{self.provider_name}' not found.",
            )
        self.result_ready.emit(health)


class SettingsView(QWidget):
    """Settings interface for configuring AI providers, models, keys, and system parameters."""

    settings_updated = Signal()

    def __init__(
        self,
        settings: Optional[AppSettings] = None,
        provider_manager: Optional[ProviderManager] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings or get_settings()
        self.provider_manager = provider_manager or get_provider_manager()
        self._test_worker: Optional[ConnectionTestWorker] = None
        self._init_ui()
        self._load_current_values()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        # Title
        title_label = QLabel("VOID AI Settings & Provider Configuration")
        title_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #F8FAFC;")
        layout.addWidget(title_label)

        # Group 1: Active Provider Selection
        prov_group = QGroupBox("Active Intelligence Provider")
        prov_layout = QFormLayout(prov_group)
        prov_layout.setSpacing(12)

        self.provider_combo = QComboBox()
        self.provider_combo.addItems(["Gemini", "OpenAI", "OpenAI-Compatible"])
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        prov_layout.addRow("Active Provider:", self.provider_combo)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        prov_layout.addRow("Active Model:", self.model_combo)

        self.fallback_combo = QComboBox()
        self.fallback_combo.addItems(["None", "Gemini", "OpenAI", "OpenAI-Compatible"])
        prov_layout.addRow("Fallback Alternative:", self.fallback_combo)

        layout.addWidget(prov_group)

        # Group 2: Provider Credentials & Endpoints
        cred_group = QGroupBox("Provider Credentials & Endpoints")
        cred_layout = QFormLayout(cred_group)
        cred_layout.setSpacing(12)

        # API Key Field with Show/Hide toggle
        key_row = QHBoxLayout()
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("Enter provider API key...")
        key_row.addWidget(self.api_key_input)

        self.toggle_key_btn = QPushButton("Show")
        self.toggle_key_btn.setFixedWidth(60)
        self.toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self.toggle_key_btn)

        cred_layout.addRow("API Key:", key_row)

        self.endpoint_input = QLineEdit()
        self.endpoint_input.setPlaceholderText("http://localhost:11434/v1")
        cred_layout.addRow("Endpoint URL:", self.endpoint_input)

        # Test Connection Row
        test_row = QHBoxLayout()
        self.test_btn = QPushButton("Test Connection")
        self.test_btn.clicked.connect(self.test_active_connection)
        test_row.addWidget(self.test_btn)

        self.test_status_label = QLabel("Ready to test.")
        self.test_status_label.setStyleSheet("color: #94A3B8; font-size: 11px;")
        test_row.addWidget(self.test_status_label)
        test_row.addStretch()

        cred_layout.addRow("", test_row)

        layout.addWidget(cred_group)

        # Group 3: Execution Preferences
        exec_group = QGroupBox("Execution & Limits")
        exec_layout = QFormLayout(exec_group)
        exec_layout.setSpacing(12)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(5, 300)
        self.timeout_spin.setSuffix(" seconds")
        exec_layout.addRow("Request Timeout:", self.timeout_spin)

        self.tokens_spin = QSpinBox()
        self.tokens_spin.setRange(256, 32768)
        self.tokens_spin.setSingleStep(512)
        exec_layout.addRow("Max Output Tokens:", self.tokens_spin)

        self.streaming_check = QCheckBox("Enable Response Streaming")
        exec_layout.addRow("", self.streaming_check)

        layout.addWidget(exec_group)

        # Bottom Action Bar
        bottom_row = QHBoxLayout()
        bottom_row.addStretch()

        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("primaryButton")
        save_btn.clicked.connect(self.save_all_settings)
        bottom_row.addWidget(save_btn)

        layout.addLayout(bottom_row)
        layout.addStretch()

    def _toggle_key_visibility(self) -> None:
        if self.api_key_input.echoMode() == QLineEdit.EchoMode.Password:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_key_btn.setText("Hide")
        else:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_key_btn.setText("Show")

    def _on_provider_changed(self) -> None:
        current_prov = self.provider_combo.currentText().lower().replace("-", "_")
        self.model_combo.clear()

        if current_prov == "gemini":
            self.model_combo.addItems(["gemini-1.5-flash", "gemini-1.5-pro", "gemini-2.0-flash-exp"])
            self.endpoint_input.setEnabled(False)
            curr_key = secrets.get_secret("GEMINI_API_KEY", fallback_env="GEMINI_API_KEY")
            self.api_key_input.setText(curr_key or "")
        elif current_prov == "openai":
            self.model_combo.addItems(["gpt-4o-mini", "gpt-4o", "gpt-3.5-turbo", "o1-mini"])
            self.endpoint_input.setEnabled(False)
            curr_key = secrets.get_secret("OPENAI_API_KEY", fallback_env="OPENAI_API_KEY")
            self.api_key_input.setText(curr_key or "")
        else:
            self.model_combo.addItems(["llama3", "mistral", "qwen", "custom-model"])
            self.endpoint_input.setEnabled(True)
            compat_cfg = self.settings.providers.get("openai_compatible")
            if compat_cfg and compat_cfg.endpoint:
                self.endpoint_input.setText(compat_cfg.endpoint)
            curr_key = secrets.get_secret("OPENAI_COMPATIBLE_API_KEY", fallback_env="OPENAI_COMPATIBLE_API_KEY")
            self.api_key_input.setText(curr_key or "")

    def _load_current_values(self) -> None:
        prov_map = {"gemini": 0, "openai": 1, "openai_compatible": 2}
        idx = prov_map.get(self.settings.active_provider, 0)
        self.provider_combo.setCurrentIndex(idx)
        self._on_provider_changed()

        self.model_combo.setCurrentText(self.settings.active_model)
        self.timeout_spin.setValue(self.settings.request_timeout)
        self.tokens_spin.setValue(self.settings.max_output_tokens)
        self.streaming_check.setChecked(self.settings.streaming_enabled)

    def test_active_connection(self) -> None:
        """Run connectivity check off the GUI thread."""
        current_prov = self.provider_combo.currentText().lower().replace("-", "_")
        # Save temp secret into SecretManager so the test uses current input
        temp_key = self.api_key_input.text().strip()
        if temp_key:
            if current_prov == "gemini":
                secrets.set_secret("GEMINI_API_KEY", temp_key)
            elif current_prov == "openai":
                secrets.set_secret("OPENAI_API_KEY", temp_key)
            else:
                secrets.set_secret("OPENAI_COMPATIBLE_API_KEY", temp_key)

        self.test_status_label.setText("Testing connection...")
        self.test_btn.setEnabled(False)

        self._test_worker = ConnectionTestWorker(
            provider_manager=self.provider_manager,
            provider_name=current_prov,
            parent=self,
        )
        self._test_worker.result_ready.connect(self._on_test_completed)
        self._test_worker.start()

    def _on_test_completed(self, health: ProviderHealth) -> None:
        self.test_btn.setEnabled(True)
        if health.is_healthy:
            self.test_status_label.setText(
                f"Operational ({health.latency_ms}ms) - {health.status_message}"
            )
            self.test_status_label.setStyleSheet("color: #10B981; font-weight: bold;")
        else:
            self.test_status_label.setText(f"Failed: {health.status_message}")
            self.test_status_label.setStyleSheet("color: #EF4444; font-weight: bold;")

    def save_all_settings(self) -> None:
        """Save settings and credentials safely."""
        current_prov = self.provider_combo.currentText().lower().replace("-", "_")
        model = self.model_combo.currentText().strip()
        new_key = self.api_key_input.text().strip()
        endpoint = self.endpoint_input.text().strip()

        # Update in-memory secret store
        if new_key:
            if current_prov == "gemini":
                secrets.set_secret("GEMINI_API_KEY", new_key)
            elif current_prov == "openai":
                secrets.set_secret("OPENAI_API_KEY", new_key)
            else:
                secrets.set_secret("OPENAI_COMPATIBLE_API_KEY", new_key)

        # Update AppSettings
        self.settings.active_provider = current_prov
        self.settings.active_model = model
        self.settings.request_timeout = self.timeout_spin.value()
        self.settings.max_output_tokens = self.tokens_spin.value()
        self.settings.streaming_enabled = self.streaming_check.isChecked()

        # Provider-specific config
        prov_cfg = self.settings.providers.get(current_prov)
        if prov_cfg:
            prov_cfg.model = model
            prov_cfg.timeout_seconds = self.timeout_spin.value()
            prov_cfg.max_output_tokens = self.tokens_spin.value()
            prov_cfg.streaming_enabled = self.streaming_check.isChecked()
            if current_prov == "openai_compatible" and endpoint:
                prov_cfg.endpoint = endpoint

        fallback_choice = self.fallback_combo.currentText()
        if fallback_choice != "None":
            fb_key = fallback_choice.lower().replace("-", "_")
            if prov_cfg:
                prov_cfg.fallback_provider = fb_key

        save_settings(self.settings)
        QMessageBox.information(self, "Settings Saved", "Application settings updated successfully.")
        self.settings_updated.emit()
