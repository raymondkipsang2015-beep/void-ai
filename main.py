#!/usr/bin/env python3
"""VOID AI — Independent Desktop Artificial Intelligence Assistant.

Main desktop entry point.
Part 1 of 10: Complete Foundation, Core Architecture, and Intelligence Engine.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from void_ai.config.environment import load_environment
from void_ai.config.settings import get_settings
from void_ai.database.initialization import initialize_database
from void_ai.diagnostics.logging_config import get_logger, setup_logging


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="VOID AI — Independent Desktop Artificial Intelligence Assistant"
    )
    parser.add_argument(
        "--test-startup",
        action="store_true",
        help="Run comprehensive startup verification and exit immediately.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Force Qt offscreen rendering for headless server environments.",
    )
    return parser.parse_args()


def main() -> int:
    """Application startup lifecycle orchestrator."""
    args = parse_arguments()

    # Step 1: Discover and load .env configuration
    load_environment()

    # Step 2: Load and validate settings
    settings = get_settings()

    # Step 3: Initialize structured logging
    logger = setup_logging(
        log_file_path=settings.log_file_path,
        log_level=settings.logging_level,
    )
    logger.info("=" * 60)
    logger.info(f"Starting {settings.app_name} v{settings.app_version}")
    logger.info("=" * 60)

    # Step 4: Initialize and verify SQLite local database
    try:
        db = initialize_database(settings.database_path)
        logger.info(f"Database operational at {settings.database_path}")
    except Exception as e:
        logger.critical(f"Database initialization failure: {e}", exc_info=True)
        return 1

    # Step 5: Configure Qt platform
    if args.headless or "DISPLAY" not in os.environ:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        logger.info("Configured Qt QPA platform: offscreen")

    # Step 6: Initialize PySide6 GUI Application
    from PySide6.QtWidgets import QApplication
    from void_ai.core.engine import get_engine
    from void_ai.ui.main_window import MainWindow

    app = QApplication.instance()
    if not app:
        app = QApplication(sys.argv)
    app.setApplicationName(settings.app_name)
    app.setApplicationVersion(settings.app_version)

    engine = get_engine()
    window = MainWindow(engine=engine, settings=settings)

    if args.test_startup:
        logger.info("Running automated startup check...")
        window.show()
        # Verify active conversation creation
        test_conv = engine.create_conversation("Startup Verification Chat")
        assert test_conv.id is not None
        window.chat_view.refresh_conversation_list()
        window.status_view.refresh_diagnostics()
        window.close()
        logger.info("Startup self-check passed successfully with all systems verified.")
        return 0

    window.show()
    logger.info("Main application window displayed. Entering event loop.")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
