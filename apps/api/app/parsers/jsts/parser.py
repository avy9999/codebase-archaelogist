from __future__ import annotations

import re
from pathlib import Path

from app.parsers.base import ParsedCall, ParsedFileResult, ParsedImport, ParsedSymbol
from app.parsers.common import find_matching_brace_line, line_number_at, strip_comments_preserve_lines

_ES_IMPORT_RE = re.compile(
    r'^[ \t]*(?:import|export)\s+(?:type\s+)?(?:[\w*{}\s,$]+?\s+from\s+)?["\']([^"\']+)["\']',
    re.MULTILINE,
)
_REQUIRE_RE = re.compile(r'\brequire\s*\(\s*["\']([^"\']+)["\']\s*\)')
_DYN_IMPORT_RE = re.compile(r'\bimport\s*\(\s*["\']([^"\']+)["\']\s*\)')

_CLASS_RE = re.compile(
    r'\b(?:export\s+(?:default\s+)?)?(?:abstract\s+)?(class|interface)\s+([A-Za-z_$][\w$]*)'
    r'(?:\s+extends\s+([A-Za-z_$][\w$.]*))?'
    r'(?:\s+implements\s+([^{]+))?\s*\{',
    re.MULTILINE,
)
_FUNC_RE = re.compile(
    r'^[ \t]*(?:export\s+(?:default\s+)?)?(async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\(',
    re.MULTILINE,
)
_ARROW_RE = re.compile(
    r'^[ \t]*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+)?=>\s*\{',
    re.MULTILINE,
)
_METHOD_RE = re.compile(
    r'^[ \t]*(?:public|private|protected|static|readonly|override|get|set|\s)*(async\s+)?([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\([^;{}]*\)\s*(?::[^{;]+)?\{',
    re.MULTILINE,
)
_TYPE_RE = re.compile(r'^[ \t]*(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*=', re.MULTILINE)
_CALL_RE = re.compile(r'\b([A-Za-z_$][\w$]*)\s*\(')

_IGNORE_METHODS = frozenset(
    {"if", "for", "while", "switch", "catch", "function", "return", "typeof", "import", "super"}
)
_ENTRY_NAMES = frozenset(
    {"main.ts", "main.tsx", "main.js", "main.jsx", "index.ts", "index.tsx", "index.js", "server.ts", "server.js", "app.ts", "app.tsx", "app.js"}
)


def parse_jsts_source(rel_path: str, source: str, language: str = "typescript") -> ParsedFileResult:
    result = ParsedFileResult(file_path=rel_path, language=language)
    seen_imports: set[tuple[str, int]] = set()

    for pattern, is_from in ((_ES_IMPORT_RE, True), (_REQUIRE_RE, False), (_DYN_IMPORT_RE, False)):
        for m in pattern.finditer(source):
            line_start = source.rfind("\n", 0, m.start()) + 1
            prefix = source[line_start : m.start()]
            if "//" in prefix:
                continue
            spec = m.group(1).strip()
            line_no = line_number_at(source, m.start())
            if (spec, line_no) in seen_imports:
                continue
            seen_imports.add((spec, line_no))
            result.imports.append(
                ParsedImport(
                    module=spec,
                    level=1 if spec.startswith(".") else 0,
                    is_from=is_from,
                    line=line_no,
                    raw_statement=m.group(0).strip()[:160],
                )
            )

    cleaned = strip_comments_preserve_lines(source)
    seen_qnames: set[str] = set()
    class_ranges: list[tuple[int, int, str]] = []

    for m in _CLASS_RE.finditer(cleaned):
        name = m.group(2)
        brace_idx = cleaned.find("{", m.end() - 1)
        if brace_idx == -1:
            continue
        start_line = line_number_at(cleaned, m.start())
        end_line = find_matching_brace_line(cleaned, brace_idx)
        bases: list[str] = []
        if m.group(3):
            bases.append(m.group(3).split(".")[-1])
        if m.group(4):
            for impl in m.group(4).split(","):
                b = impl.strip().split("<")[0].split(".")[-1]
                if b:
                    bases.append(b)
        class_ranges.append((start_line, end_line, name))
        seen_qnames.add(name)
        result.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=name,
                kind="class",
                start_line=start_line,
                end_line=end_line,
                bases=bases,
            )
        )

    for m in _FUNC_RE.finditer(cleaned):
        is_async = bool(m.group(1))
        name = m.group(2)
        brace_idx = cleaned.find("{", m.end())
        start_line = line_number_at(cleaned, m.start())
        end_line = find_matching_brace_line(cleaned, brace_idx) if brace_idx != -1 else start_line
        if name in seen_qnames:
            continue
        seen_qnames.add(name)
        result.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=name,
                kind="function",
                start_line=start_line,
                end_line=end_line,
                is_async=is_async,
            )
        )
        if brace_idx != -1:
            body_slice = "\n".join(cleaned[brace_idx:].splitlines()[: max(0, end_line - start_line + 1)])
            for cm in _CALL_RE.finditer(body_slice):
                callee = cm.group(1)
                if callee not in _IGNORE_METHODS and callee != name:
                    result.calls.append(ParsedCall(caller_qualified_name=name, callee_name=callee, line=start_line))

    for m in _ARROW_RE.finditer(cleaned):
        name = m.group(1)
        is_async = bool(m.group(2))
        brace_idx = cleaned.find("{", m.end() - 1)
        start_line = line_number_at(cleaned, m.start())
        end_line = find_matching_brace_line(cleaned, brace_idx) if brace_idx != -1 else start_line
        if name in seen_qnames:
            continue
        seen_qnames.add(name)
        result.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=name,
                kind="function",
                start_line=start_line,
                end_line=end_line,
                is_async=is_async,
            )
        )

    for m in _METHOD_RE.finditer(cleaned):
        is_async = bool(m.group(1))
        name = m.group(2)
        if name in _IGNORE_METHODS:
            continue
        start_line = line_number_at(cleaned, m.start())
        enclosing = [cn for s, e, cn in class_ranges if s < start_line <= e]
        if not enclosing:
            continue
        parent = enclosing[-1]
        qname = f"{parent}.{name}"
        if qname in seen_qnames:
            continue
        brace_idx = cleaned.find("{", m.end() - 1)
        end_line = find_matching_brace_line(cleaned, brace_idx) if brace_idx != -1 else start_line
        seen_qnames.add(qname)
        result.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=qname,
                kind="method",
                start_line=start_line,
                end_line=end_line,
                parent_qualified_name=parent,
                is_async=is_async,
            )
        )

    for m in _TYPE_RE.finditer(cleaned):
        name = m.group(1)
        if name in seen_qnames:
            continue
        start_line = line_number_at(cleaned, m.start())
        seen_qnames.add(name)
        result.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=name,
                kind="class",
                start_line=start_line,
                end_line=start_line,
            )
        )

    fname = Path(rel_path).name.lower()
    if fname in _ENTRY_NAMES and "test" not in rel_path.lower():
        result.is_entry_point = True
        result.entry_point_reason = f"Matches common entry filename `{Path(rel_path).name}`"

    return result


def parse_jsts_file(workspace_root: Path, rel_path: str, language: str = "typescript") -> ParsedFileResult:
    try:
        source = (workspace_root / Path(rel_path)).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return ParsedFileResult(file_path=rel_path, language=language, parse_error=f"Could not read file: {exc}")
    return parse_jsts_source(rel_path, source, language=language)
