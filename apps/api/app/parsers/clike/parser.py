from __future__ import annotations

import re
from pathlib import Path

from app.parsers.base import ParsedCall, ParsedFileResult, ParsedImport, ParsedSymbol
from app.parsers.common import line_number_at, find_matching_brace_line, strip_comments_preserve_lines

_INCLUDE_RE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*([<"])([^>"]+)[>"]', re.MULTILINE)
_CLASS_RE = re.compile(
    r'\b(class|struct|enum\s+class|enum)\s+([A-Za-z_]\w*)(?:\s*:\s*([^{;]+))?\s*\{',
    re.MULTILINE,
)
_BASE_RE = re.compile(r'(?:public|protected|private|virtual|\s)*([A-Za-z_][\w:]*)')
_NAMESPACE_RE = re.compile(r'\bnamespace\s+([A-Za-z_]\w*)\s*\{')

# Matches free functions and out-of-line C++ methods ending in `{` (excluding control keywords)
_FUNC_DEF_RE = re.compile(
    r'^[ \t]*(?:template\s*<[^>]*>\s*)?'
    r'(?:(?:inline|static|virtual|constexpr|explicit|extern|friend|const|unsigned|signed|long|short|auto|volatile)\s+)*'
    r'(?:[A-Za-z_][\w:<>]*[*&\s]+)?'
    r'([A-Za-z_]\w*(?:::[A-Za-z_~]\w*)*)\s*\(([^;{}]*)\)\s*'
    r'(?:const\s*)?(?:noexcept(?:\([^)]*\))?\s*)?(?:override\s*)?(?:final\s*)?'
    r'(?::[^{;]+)?\{',
    re.MULTILINE,
)

# Matches function/method declarations inside headers ending in `;`
_HEADER_DECL_RE = re.compile(
    r'^[ \t]*(?:(?:static|inline|virtual|constexpr|explicit|extern)\s+)*'
    r'(?:[A-Za-z_][\w:<>]*[*&\s]+)+'
    r'([A-Za-z_~]\w*)\s*\([^;{}]*\)\s*(?:const\s*)?(?:noexcept\s*)?(?:override\s*)?(?:=\s*(?:0|default|delete))?\s*;',
    re.MULTILINE,
)

_CONTROL_KEYWORDS = frozenset(
    {"if", "for", "while", "switch", "catch", "else", "do", "return", "sizeof", "alignof", "decltype", "namespace"}
)

_CALL_RE = re.compile(r'\b([A-Za-z_]\w*)\s*\(')

_ENTRY_NAMES = frozenset({"main.cpp", "main.cc", "main.cxx", "main.c", "app.cpp", "winmain.cpp"})


def _parse_bases(raw_bases: str | None) -> list[str]:
    if not raw_bases:
        return []
    bases: list[str] = []
    for part in raw_bases.split(","):
        cleaned = part.strip()
        m = _BASE_RE.search(cleaned)
        if m:
            b = m.group(1).strip()
            if b and b not in ("public", "protected", "private", "virtual", "final"):
                bases.append(b.split("::")[-1])
    return bases


def parse_clike_source(rel_path: str, source: str, language: str = "cpp") -> ParsedFileResult:
    """Extract C/C++ #include relationships, types, inheritance, functions, and methods."""
    result = ParsedFileResult(file_path=rel_path, language=language)
    is_header = Path(rel_path).suffix.lower() in (".h", ".hpp", ".hh", ".hxx")

    # 1. Extract #include statements directly from original source (ignoring commented-out lines)
    for m in _INCLUDE_RE.finditer(source):
        line_start = source.rfind("\n", 0, m.start()) + 1
        prefix = source[line_start : m.start()]
        if "//" in prefix or "/*" in prefix:
            continue
        delim = m.group(1)
        inc_target = m.group(2).strip()
        line_no = line_number_at(source, m.start())
        result.imports.append(
            ParsedImport(
                module=inc_target,
                imported_names=[],
                level=1 if delim == '"' else 0,  # level=1 marks local quoted include, 0 marks angle-bracket
                is_from=False,
                line=line_no,
                raw_statement=f'#include {delim}{inc_target}{">" if delim == "<" else delim}',
            )
        )

    cleaned = strip_comments_preserve_lines(source)

    # Track namespace ranges so qualified names stay accurate
    ns_ranges: list[tuple[int, int, str]] = []
    for m in _NAMESPACE_RE.finditer(cleaned):
        brace_idx = cleaned.find("{", m.end() - 1)
        if brace_idx != -1:
            ns_ranges.append((line_number_at(cleaned, m.start()), find_matching_brace_line(cleaned, brace_idx), m.group(1)))

    # 2. Extract classes, structs, and enums
    type_ranges: list[tuple[int, int, str]] = []
    seen_qnames: set[str] = set()
    for m in _CLASS_RE.finditer(cleaned):
        kw = m.group(1)
        name = m.group(2)
        bases_raw = m.group(3)
        if name in _CONTROL_KEYWORDS:
            continue
        brace_idx = cleaned.find("{", m.end() - 1)
        if brace_idx == -1:
            continue
        start_line = line_number_at(cleaned, m.start())
        end_line = find_matching_brace_line(cleaned, brace_idx)
        # Only treat enum/struct/class as a class node
        kind = "class"
        if kw.startswith("enum"):
            bases_raw = None
        enclosing_ns = [ns for s, e, ns in ns_ranges if s < start_line <= e]
        enclosing_cls = [cn for s, e, cn in type_ranges if s < start_line <= e]
        parent = enclosing_cls[-1] if enclosing_cls else (enclosing_ns[-1] if enclosing_ns else None)
        qname = f"{parent}::{name}" if parent else name
        if qname in seen_qnames:
            continue
        seen_qnames.add(qname)
        type_ranges.append((start_line, end_line, qname))
        result.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=qname,
                kind=kind,
                start_line=start_line,
                end_line=end_line,
                parent_qualified_name=enclosing_cls[-1] if enclosing_cls else None,
                bases=_parse_bases(bases_raw),
            )
        )

    # 3. Extract function and method definitions
    func_ranges: list[tuple[int, int, str]] = []
    for m in _FUNC_DEF_RE.finditer(cleaned):
        raw_name = m.group(1).strip()
        short_name = raw_name.split("::")[-1]
        if short_name in _CONTROL_KEYWORDS or raw_name in _CONTROL_KEYWORDS:
            continue
        brace_idx = cleaned.find("{", m.end() - 1)
        if brace_idx == -1:
            continue
        start_line = line_number_at(cleaned, m.start())
        end_line = find_matching_brace_line(cleaned, brace_idx)

        enclosing_cls = [cn for s, e, cn in type_ranges if s < start_line <= e]
        parent_cls: str | None = None
        if "::" in raw_name:
            kind = "method"
            parent_cls = "::".join(raw_name.split("::")[:-1])
            qname = raw_name
        elif enclosing_cls:
            kind = "method"
            parent_cls = enclosing_cls[-1]
            qname = f"{parent_cls}::{short_name}"
        else:
            kind = "function"
            enclosing_ns = [ns for s, e, ns in ns_ranges if s < start_line <= e]
            qname = f"{enclosing_ns[-1]}::{short_name}" if enclosing_ns else short_name

        if qname in seen_qnames:
            continue
        seen_qnames.add(qname)
        func_ranges.append((start_line, end_line, qname))
        result.symbols.append(
            ParsedSymbol(
                name=short_name,
                qualified_name=qname,
                kind=kind,
                start_line=start_line,
                end_line=end_line,
                parent_qualified_name=parent_cls if enclosing_cls else None,
            )
        )

        if short_name == "main" and kind == "function":
            result.is_entry_point = True
            result.entry_point_reason = "Defines `main()` entry function"

        # Extract conservative direct calls inside function body
        body_end_idx = m.end()
        # Find rough slice ending at end_line
        body_text = cleaned[body_end_idx:]
        lines_limit = max(0, end_line - start_line + 1)
        body_slice = "\n".join(body_text.splitlines()[:lines_limit])
        for cm in _CALL_RE.finditer(body_slice):
            callee = cm.group(1)
            if callee in _CONTROL_KEYWORDS or callee == short_name:
                continue
            call_line = start_line + body_slice.count("\n", 0, cm.start())
            result.calls.append(ParsedCall(caller_qualified_name=qname, callee_name=callee, line=call_line))

    # 4. For header files, also extract declarations inside classes or top-level (avoid duplicates)
    if is_header:
        for m in _HEADER_DECL_RE.finditer(cleaned):
            name = m.group(1)
            if name in _CONTROL_KEYWORDS:
                continue
            start_line = line_number_at(cleaned, m.start())
            enclosing_cls = [cn for s, e, cn in type_ranges if s < start_line <= e]
            parent_cls = enclosing_cls[-1] if enclosing_cls else None
            qname = f"{parent_cls}::{name}" if parent_cls else name
            if qname in seen_qnames:
                continue
            seen_qnames.add(qname)
            result.symbols.append(
                ParsedSymbol(
                    name=name,
                    qualified_name=qname,
                    kind="method" if parent_cls else "function",
                    start_line=start_line,
                    end_line=start_line,
                    parent_qualified_name=parent_cls,
                )
            )

    if not result.is_entry_point and Path(rel_path).name.lower() in _ENTRY_NAMES:
        result.is_entry_point = True
        result.entry_point_reason = f"Matches common entry filename `{Path(rel_path).name}`"

    return result


def parse_clike_file(workspace_root: Path, rel_path: str, language: str = "cpp") -> ParsedFileResult:
    try:
        source = (workspace_root / Path(rel_path)).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return ParsedFileResult(file_path=rel_path, language=language, parse_error=f"Could not read file: {exc}")
    return parse_clike_source(rel_path, source, language=language)
