"""Environment loading and discovery for VOID AI."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

from void_ai.security.secrets import secrets


def find_project_root() -> Path:
    """Find the project root by locating the VOID_AI markers or pyproject/requirements."""
    current = Path(__file__).resolve().parent
    for parent in [current] + list(current.parents):
        if (parent / "requirements.txt").exists() or (parent / "main.py").exists():
            return parent
    return Path.cwd()


def load_environment(env_file_path: Path | str | None = None) -> bool:
    """Load environment variables from .env file into os.environ and register secrets."""
    if env_file_path is None:
        root = find_project_root()
        target = root / ".env"
    else:
        target = Path(env_file_path)

    loaded = False
    if target.exists() and target.is_file():
        load_dotenv(dotenv_path=target, override=True)
        loaded = True

    # Register known API keys into SecretManager from environment
    gemini_key = os.getenv("GEMINI_API_KEY")
    if gemini_key:
        secrets.set_secret("GEMINI_API_KEY", gemini_key)

    openai_key = os.getenv("OPENAI_API_KEY")
    if openai_key:
        secrets.set_secret("OPENAI_API_KEY", openai_key)

    compat_key = os.getenv("OPENAI_COMPATIBLE_API_KEY")
    if compat_key:
        secrets.set_secret("OPENAI_COMPATIBLE_API_KEY", compat_key)

    return loaded
