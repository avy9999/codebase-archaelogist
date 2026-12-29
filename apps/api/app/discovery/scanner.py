from __future__ import annotations

import hashlib
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from app.core.config import IGNORED_DIRS, IGNORED_DIR_SUFFIXES, IGNORED_FILENAMES, MAX_SINGLE_FILE_BYTES
from app.core.security import safe_to_posix_rel

EXTENSION_LANGUAGE_MAP: dict[str, tuple[str, str]] = {
    ".py": ("python", "source"),
    ".pyi": ("python", "source"),
    ".js": ("javascript", "source"),
    ".jsx": ("javascript", "source"),
    ".mjs": ("javascript", "source"),
    ".cjs": ("javascript", "source"),
    ".ts": ("typescript", "source"),
    ".tsx": ("typescript", "source"),
    ".java": ("java", "source"),
    ".go": ("go", "source"),
    ".rs": ("rust", "source"),
    ".c": ("c", "source"),
    ".h": ("c", "source"),
    ".cpp": ("cpp", "source"),
    ".cc": ("cpp", "source"),
    ".cxx": ("cpp", "source"),
    ".hpp": ("cpp", "source"),
    ".hh": ("cpp", "source"),
    ".hxx": ("cpp", "source"),
    ".rb": ("ruby", "source"),
    ".php": ("php", "source"),
    ".cs": ("csharp", "source"),
    ".kt": ("kotlin", "source"),
    ".swift": ("swift", "source"),
    ".sql": ("sql", "source"),
    ".sh": ("shell", "source"),
    ".html": ("html", "source"),
    ".css": ("css", "source"),
    ".scss": ("css", "source"),
    ".json": ("json", "config"),
    ".toml": ("toml", "config"),
    ".yaml": ("yaml", "config"),
    ".yml": ("yaml", "config"),
    ".ini": ("ini", "config"),
    ".cfg": ("ini", "config"),
    ".env.example": ("config", "config"),
    ".md": ("markdown", "doc"),
    ".rst": ("rst", "doc"),
    ".txt": ("text", "doc"),
}

SPECIAL_FILENAMES: dict[str, tuple[str, str]] = {
    "Dockerfile": ("docker", "config"),
    "Makefile": ("make", "config"),
    "requirements.txt": ("text", "config"),
    "pyproject.toml": ("toml", "config"),
    "setup.py": ("python", "config"),
    "setup.cfg": ("ini", "config"),
    "package.json": ("json", "config"),
    "tsconfig.json": ("json", "config"),
    "README.md": ("markdown", "doc"),
    "LICENSE": ("text", "doc"),
}

BINARY_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".svgz",
        ".pdf", ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
        ".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".a", ".pyc", ".pyo",
        ".whl", ".egg", ".class", ".jar", ".war", ".woff", ".woff2", ".ttf",
        ".otf", ".eot", ".mp3", ".mp4", ".wav", ".mov", ".avi", ".webm",
        ".sqlite", ".sqlite3", ".db", ".pickle", ".pkl", ".parquet",
    }
)


@dataclass(slots=True)
class DiscoveredFile:
    path: str  # POSIX relative path inside workspace
    language: str
    file_type: str  # source | config | test | doc
    line_count: int
    size_bytes: int
    content_hash: str


@dataclass(slots=True)
class DiscoveryResult:
    files: list[DiscoveredFile]
    directories: list[str]
    primary_languages: list[dict[str, object]]
    skipped_binary_or_large: int


def _is_binary_bytes(sample: bytes) -> bool:
    return b"\x00" in sample


def _classify_file(rel_path: str, file_name: str) -> tuple[str, str]:
    if file_name in SPECIAL_FILENAMES:
        lang, ftype = SPECIAL_FILENAMES[file_name]
    else:
        ext = Path(file_name).suffix.lower()
        lang, ftype = EXTENSION_LANGUAGE_MAP.get(ext, ("other", "other"))

    lower_rel = rel_path.lower()
    lower_name = file_name.lower()
    if ftype == "source" and (
        lower_rel.startswith("tests/")
        or "/tests/" in lower_rel
        or lower_name.startswith("test_")
        or lower_name.endswith("_test.py")
        or lower_name == "conftest.py"
    ):
        ftype = "test"
    return lang, ftype


def discover_files(workspace_root: Path) -> DiscoveryResult:
    """Walk a repository workspace and return classified non-binary text files and directories."""
    files: list[DiscoveredFile] = []
    dir_set: set[str] = set()
    skipped = 0
    lang_counter: Counter[str] = Counter()

    root_resolved = workspace_root.resolve()
    for dirpath, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in IGNORED_DIRS and not any(d.endswith(sfx) for sfx in IGNORED_DIR_SUFFIXES)
        )
        cur_dir = Path(dirpath)
        if cur_dir != root_resolved:
            rel_dir = safe_to_posix_rel(cur_dir, root_resolved)
            dir_set.add(rel_dir)

        for fname in sorted(filenames):
            if fname in IGNORED_FILENAMES:
                continue
            ext = Path(fname).suffix.lower()
            if ext in BINARY_EXTENSIONS:
                skipped += 1
                continue

            fpath = cur_dir / fname
            if fpath.is_symlink():
                skipped += 1
                continue

            try:
                size = fpath.stat().st_size
            except OSError:
                skipped += 1
                continue

            if size > MAX_SINGLE_FILE_BYTES:
                skipped += 1
                continue

            try:
                raw = fpath.read_bytes()
            except OSError:
                skipped += 1
                continue

            if _is_binary_bytes(raw[:4096]):
                skipped += 1
                continue

            text = raw.decode("utf-8", errors="replace")
            line_count = len(text.splitlines()) if text else 0
            content_hash = hashlib.sha256(raw).hexdigest()[:16]
            rel_path = safe_to_posix_rel(fpath, root_resolved)
            language, file_type = _classify_file(rel_path, fname)

            files.append(
                DiscoveredFile(
                    path=rel_path,
                    language=language,
                    file_type=file_type,
                    line_count=line_count,
                    size_bytes=size,
                    content_hash=content_hash,
                )
            )

            # Ensure parent directories exist in dir_set
            parent = Path(rel_path).parent.as_posix()
            while parent and parent != ".":
                dir_set.add(parent)
                parent = Path(parent).parent.as_posix()

            if language not in ("other", "markdown", "text", "rst"):
                lang_counter[language] += 1

    total_lang_files = sum(lang_counter.values()) or 1
    primary_languages = [
        {"language": lang, "file_count": count, "percentage": round((count / total_lang_files) * 100, 1)}
        for lang, count in lang_counter.most_common(8)
    ]

    return DiscoveryResult(
        files=files,
        directories=sorted(dir_set),
        primary_languages=primary_languages,
        skipped_binary_or_large=skipped,
    )
