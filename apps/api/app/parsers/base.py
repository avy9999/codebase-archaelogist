from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ParsedSymbol:
    name: str
    qualified_name: str
    kind: str  # class | function | method
    start_line: int
    end_line: int
    parent_qualified_name: str | None = None
    is_async: bool = False
    bases: list[str] = field(default_factory=list)
    docstring_summary: str | None = None


@dataclass(slots=True)
class ParsedImport:
    module: str  # e.g. "app.models.user" or "base" (for relative)
    imported_names: list[str] = field(default_factory=list)
    level: int = 0  # 0 = absolute, >=1 = relative leading dots
    is_from: bool = False
    line: int = 1
    raw_statement: str = ""


@dataclass(slots=True)
class ParsedCall:
    caller_qualified_name: str | None  # None = module-level
    callee_name: str
    line: int


@dataclass(slots=True)
class ParsedFileResult:
    file_path: str
    language: str
    symbols: list[ParsedSymbol] = field(default_factory=list)
    imports: list[ParsedImport] = field(default_factory=list)
    calls: list[ParsedCall] = field(default_factory=list)
    is_entry_point: bool = False
    entry_point_reason: str | None = None
    parse_error: str | None = None
