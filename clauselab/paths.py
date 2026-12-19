"""Filesystem locations. Paths are anchored to the source checkout."""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent
CONFIG_DIR = PROJECT_ROOT / "config"
REPORTS_DIR = PROJECT_ROOT / "reports"


def data_dir() -> Path:
    """Return CLAUSELAB_DATA_DIR, or the repository's data/ directory."""
    configured = os.environ.get("CLAUSELAB_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    return PROJECT_ROOT / "data"


def data_path(*parts: str) -> Path:
    return data_dir().joinpath(*parts)


def load_dotenv_file() -> None:
    """Load a local .env without overriding variables already set in the process."""
    candidate = PROJECT_ROOT / ".env"
    if not candidate.is_file():
        return
    for line in candidate.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
