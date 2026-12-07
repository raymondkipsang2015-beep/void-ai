"""Modern dark theme stylesheet and styling constants for VOID AI."""

DARK_THEME_QSS = """
/* Global Window and Base Widget Styling */
QWidget {
    background-color: #0B0F19;
    color: #E2E8F0;
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    selection-background-color: #4F46E5;
    selection-color: #FFFFFF;
}

QMainWindow {
    background-color: #0B0F19;
}

/* Tab Bar and Navigation */
QTabWidget::pane {
    border: 1px solid #1F2937;
    background-color: #0F172A;
    border-radius: 8px;
    top: -1px;
}

QTabBar::tab {
    background-color: #111827;
    color: #94A3B8;
    padding: 10px 20px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
    border: 1px solid #1F2937;
    border-bottom: none;
}

QTabBar::tab:selected {
    background-color: #1E293B;
    color: #38BDF8;
    border-bottom: 2px solid #38BDF8;
}

QTabBar::tab:hover:!selected {
    background-color: #1F2937;
    color: #F8FAFC;
}

/* Sidebar and List Widgets */
QListWidget {
    background-color: #0F172A;
    border: 1px solid #1E293B;
    border-radius: 8px;
    padding: 6px;
    color: #CBD5E1;
}

QListWidget::item {
    padding: 10px 12px;
    border-radius: 6px;
    margin-bottom: 4px;
    background-color: transparent;
    border: 1px solid transparent;
}

QListWidget::item:hover {
    background-color: #1E293B;
    color: #F8FAFC;
}

QListWidget::item:selected {
    background-color: #1E1B4B;
    border: 1px solid #6366F1;
    color: #818CF8;
    font-weight: 600;
}

/* Buttons */
QPushButton {
    background-color: #1E293B;
    color: #F1F5F9;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #334155;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #0F172A;
}

QPushButton:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #1E293B;
}

/* Accent Action Buttons (Send, Confirm) */
QPushButton#primaryButton {
    background-color: #4F46E5;
    color: #FFFFFF;
    border: 1px solid #6366F1;
    font-weight: 600;
}

QPushButton#primaryButton:hover {
    background-color: #4338CA;
    border-color: #818CF8;
}

QPushButton#dangerButton {
    background-color: #7F1D1D;
    color: #FCA5A5;
    border: 1px solid #991B1B;
}

QPushButton#dangerButton:hover {
    background-color: #991B1B;
    color: #FFFFFF;
}

/* Text Inputs and PlainTextEdits */
QLineEdit, QPlainTextEdit, QTextEdit {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 6px;
    padding: 8px 12px;
    color: #F8FAFC;
}

QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {
    border: 1px solid #6366F1;
    background-color: #0F172A;
}

/* ScrollBars */
QScrollBar:vertical {
    border: none;
    background: #0B0F19;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #334155;
    min-height: 20px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #475569;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* Status Bar */
QStatusBar {
    background-color: #0B0F19;
    border-top: 1px solid #1E293B;
    color: #94A3B8;
    font-size: 11px;
}

/* Group Boxes and Cards */
QGroupBox {
    border: 1px solid #1E293B;
    border-radius: 8px;
    margin-top: 18px;
    padding: 16px;
    background-color: #0F172A;
    font-weight: 600;
    color: #38BDF8;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 4px;
}

/* ComboBox */
QComboBox {
    background-color: #111827;
    border: 1px solid #1F2937;
    border-radius: 6px;
    padding: 6px 12px;
    color: #F8FAFC;
}

QComboBox:hover {
    border-color: #475569;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 20px;
    border-left: none;
}

QComboBox QAbstractItemView {
    background-color: #111827;
    border: 1px solid #1F2937;
    selection-background-color: #4F46E5;
    color: #F8FAFC;
    padding: 4px;
}

/* Progress Bar */
QProgressBar {
    border: 1px solid #1E293B;
    border-radius: 4px;
    text-align: center;
    background-color: #111827;
    color: #F1F5F9;
    height: 12px;
}

QProgressBar::chunk {
    background-color: #6366F1;
    border-radius: 3px;
}
"""
