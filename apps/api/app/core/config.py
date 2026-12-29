from __future__ import annotations

import os
from pathlib import Path

_THIS_PARENTS = Path(__file__).resolve().parents
BASE_DIR = _THIS_PARENTS[4] if len(_THIS_PARENTS) > 4 else _THIS_PARENTS[-1]
API_DIR = _THIS_PARENTS[2] if len(_THIS_PARENTS) > 2 else _THIS_PARENTS[-1]
DATA_DIR = Path(os.getenv("ARCHAEOLOGIST_DATA_DIR", str(API_DIR / "data")))
WORKSPACES_DIR = DATA_DIR / "workspaces"
DB_PATH = Path(os.getenv("ARCHAEOLOGIST_DB_PATH", str(DATA_DIR / "archaeologist.db")))
FIXTURES_DIR = Path(os.getenv("ARCHAEOLOGIST_FIXTURES_DIR", str(BASE_DIR / "fixtures")))

# Safety limits
MAX_ARCHIVE_BYTES = int(os.getenv("ARCHAEOLOGIST_MAX_ARCHIVE_BYTES", str(25 * 1024 * 1024)))  # 25 MB
MAX_UNCOMPRESSED_BYTES = int(os.getenv("ARCHAEOLOGIST_MAX_UNCOMPRESSED_BYTES", str(100 * 1024 * 1024)))  # 100 MB
MAX_FILE_COUNT = int(os.getenv("ARCHAEOLOGIST_MAX_FILE_COUNT", "5000"))
MAX_SINGLE_FILE_BYTES = int(os.getenv("ARCHAEOLOGIST_MAX_SINGLE_FILE_BYTES", str(2 * 1024 * 1024)))  # 2 MB
MAX_SOURCE_VIEW_BYTES = int(os.getenv("ARCHAEOLOGIST_MAX_SOURCE_VIEW_BYTES", str(512 * 1024)))  # 512 KB
GIT_CLONE_TIMEOUT_SECONDS = int(os.getenv("ARCHAEOLOGIST_GIT_TIMEOUT", "60"))
WORKSPACE_RETENTION_HOURS = int(os.getenv("ARCHAEOLOGIST_RETENTION_HOURS", "168"))  # 7 days

# Rate limiting (requests per window)
RATE_LIMIT_IMPORT_MAX = int(os.getenv("ARCHAEOLOGIST_RATE_LIMIT_IMPORT", "20"))
RATE_LIMIT_ANALYSE_MAX = int(os.getenv("ARCHAEOLOGIST_RATE_LIMIT_ANALYSE", "30"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("ARCHAEOLOGIST_RATE_LIMIT_WINDOW", "60"))

# CORS origins
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "ARCHAEOLOGIST_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip().rstrip("/")
]

# Ignored directory and file patterns
IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "env",
        ".env",
        "virtualenv",
        "dist",
        "build",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
        ".eggs",
        ".idea",
        ".vscode",
        ".next",
        ".nuxt",
        "coverage",
        "htmlcov",
        "site-packages",
    }
)

IGNORED_DIR_SUFFIXES: tuple[str, ...] = (".egg-info", ".dist-info")

IGNORED_FILENAMES: frozenset[str] = frozenset(
    {
        ".DS_Store",
        "Thumbs.db",
    }
)

ALLOWED_FIXTURES: dict[str, Path] = {
    "small_python_project": FIXTURES_DIR / "small_python_project",
}


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)
