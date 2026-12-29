"""Universal parser dispatcher across all supported languages."""
from __future__ import annotations

from pathlib import Path

from app.discovery.scanner import DiscoveredFile
from app.parsers.base import ParsedFileResult
from app.parsers.clike.parser import parse_clike_file
from app.parsers.extra.parser import (
    parse_go_source,
    parse_jvm_dotnet_source,
    parse_php_source,
    parse_ruby_source,
    parse_rust_source,
    parse_web_asset_source,
)
from app.parsers.jsts.parser import parse_jsts_file
from app.parsers.python.parser import parse_python_file

SUPPORTED_DEEP_LANGUAGES: frozenset[str] = frozenset(
    {
        "python",
        "c",
        "cpp",
        "javascript",
        "typescript",
        "java",
        "kotlin",
        "csharp",
        "go",
        "rust",
        "ruby",
        "php",
        "html",
        "css",
    }
)


def parse_discovered_file(workspace_root: Path, df: DiscoveredFile) -> ParsedFileResult | None:
    """Dispatch a discovered file to the appropriate deterministic parser."""
    lang = df.language
    if lang not in SUPPORTED_DEEP_LANGUAGES:
        return None

    if lang == "python":
        return parse_python_file(workspace_root, df.path)
    if lang in ("c", "cpp"):
        return parse_clike_file(workspace_root, df.path, language=lang)
    if lang in ("javascript", "typescript"):
        return parse_jsts_file(workspace_root, df.path, language=lang)

    try:
        source = (workspace_root / Path(df.path)).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return ParsedFileResult(file_path=df.path, language=lang, parse_error=f"Could not read file: {exc}")

    if lang in ("java", "kotlin", "csharp"):
        return parse_jvm_dotnet_source(df.path, source, language=lang)
    if lang == "go":
        return parse_go_source(df.path, source)
    if lang == "rust":
        return parse_rust_source(df.path, source)
    if lang == "ruby":
        return parse_ruby_source(df.path, source)
    if lang == "php":
        return parse_php_source(df.path, source)
    if lang in ("html", "css"):
        return parse_web_asset_source(df.path, source, language=lang)
    return None
