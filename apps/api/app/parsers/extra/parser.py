from __future__ import annotations

import re
from pathlib import Path

from app.parsers.base import ParsedFileResult, ParsedImport, ParsedSymbol
from app.parsers.common import find_matching_brace_line, line_number_at, strip_comments_preserve_lines

# --- Java / Kotlin / C# ---
_JVM_IMPORT_RE = re.compile(r'^[ \t]*(?:import(?:\s+static)?|using)\s+([A-Za-z_][\w.*]*)\s*;?', re.MULTILINE)
_JVM_CLASS_RE = re.compile(
    r'\b(class|interface|record|enum|struct|object)\s+([A-Za-z_]\w*)(?:\s*(?:extends|implements|:)\s*([^{;]+))?\s*\{',
    re.MULTILINE,
)
_JVM_METHOD_RE = re.compile(
    r'^[ \t]*(?:public|private|protected|internal|static|final|abstract|override|virtual|async|suspend|fun|\s)+'
    r'(?:[A-Za-z_][\w.<>,\[\]\s?]+\s+)?([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?::[^{;]+)?\{',
    re.MULTILINE,
)
_JVM_SKIP = frozenset({"if", "for", "while", "switch", "catch", "class", "interface", "record", "enum", "struct", "new", "return"})

# --- Go ---
_GO_IMPORT_SINGLE_RE = re.compile(r'^[ \t]*import\s+(?:[A-Za-z_.]\w*\s+)?"([^"]+)"', re.MULTILINE)
_GO_IMPORT_BLOCK_RE = re.compile(r'import\s*\(([^)]*)\)', re.DOTALL)
_GO_IMPORT_LINE_RE = re.compile(r'(?:[A-Za-z_.]\w*\s+)?"([^"]+)"')
_GO_TYPE_RE = re.compile(r'^[ \t]*type\s+([A-Za-z_]\w*)\s+(struct|interface)\b[^{]*\{', re.MULTILINE)
_GO_FUNC_RE = re.compile(r'^[ \t]*func\s+(?:\([^)]*\s+\*?([A-Za-z_]\w*)\)\s+)?([A-Za-z_]\w*)\s*\(', re.MULTILINE)

# --- Rust ---
_RS_MOD_RE = re.compile(r'^[ \t]*(?:pub(?:\([^)]*\))?\s+)?mod\s+([A-Za-z_]\w*)\s*;', re.MULTILINE)
_RS_USE_RE = re.compile(r'^[ \t]*(?:pub(?:\([^)]*\))?\s+)?use\s+([^;]+);', re.MULTILINE)
_RS_TYPE_RE = re.compile(r'^[ \t]*(?:pub(?:\([^)]*\))?\s+)?(struct|enum|trait)\s+([A-Za-z_]\w*)', re.MULTILINE)
_RS_FN_RE = re.compile(r'^[ \t]*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)\s*(?:<[^>]*>)?\s*\(', re.MULTILINE)
_RS_IMPL_RE = re.compile(r'^[ \t]*impl(?:<[^>]*>)?\s+(?:[A-Za-z_][\w:<>]*\s+for\s+)?([A-Za-z_]\w*)[^{]*\{', re.MULTILINE)

# --- Ruby / PHP / HTML / CSS ---
_RB_REQ_RE = re.compile(r'''^[ \t]*(?:require_relative|require|load)\s*\(?\s*['"]([^'"]+)['"]''', re.MULTILINE)
_RB_CLASS_RE = re.compile(r'^[ \t]*(class|module)\s+([A-Za-z_][\w:]*)(?:\s*<\s*([A-Za-z_][\w:]*))?', re.MULTILINE)
_RB_DEF_RE = re.compile(r'^[ \t]*def\s+(?:self\.)?([A-Za-z_][\w?!]*)', re.MULTILINE)

_PHP_USE_RE = re.compile(r'''^[ \t]*(?:use|require_once|require|include_once|include)\s*\(?\s*['"]?([^'";)\s]+)''', re.MULTILINE)
_PHP_CLASS_RE = re.compile(r'\b(class|interface|trait)\s+([A-Za-z_]\w*)(?:\s+extends\s+([A-Za-z_\\]\w*))?', re.MULTILINE)
_PHP_FN_RE = re.compile(r'\bfunction\s+([A-Za-z_]\w*)\s*\(', re.MULTILINE)

_HTML_SRC_RE = re.compile(r'''<(?:script|link|img)[^>]+(?:src|href)=['"]([^'"]+)['"]''', re.IGNORECASE)
_CSS_IMPORT_RE = re.compile(r'''@import\s+(?:url\()?['"]([^'"]+)['"]''', re.IGNORECASE)


def parse_jvm_dotnet_source(rel_path: str, source: str, language: str) -> ParsedFileResult:
    res = ParsedFileResult(file_path=rel_path, language=language)
    cleaned = strip_comments_preserve_lines(source)
    for m in _JVM_IMPORT_RE.finditer(cleaned):
        mod = m.group(1)
        res.imports.append(ParsedImport(module=mod, line=line_number_at(cleaned, m.start()), raw_statement=m.group(0).strip()))

    class_ranges: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for m in _JVM_CLASS_RE.finditer(cleaned):
        name = m.group(2)
        brace_idx = cleaned.find("{", m.end() - 1)
        if brace_idx == -1:
            continue
        sl = line_number_at(cleaned, m.start())
        el = find_matching_brace_line(cleaned, brace_idx)
        bases = [
            b.strip().split("<")[0].split(".")[-1]
            for b in (m.group(3) or "").split(",")
            if b.strip() and b.strip().split("<")[0].split(".")[-1]
        ]
        class_ranges.append((sl, el, name))
        if name not in seen:
            seen.add(name)
            res.symbols.append(ParsedSymbol(name=name, qualified_name=name, kind="class", start_line=sl, end_line=el, bases=bases))

    for m in _JVM_METHOD_RE.finditer(cleaned):
        name = m.group(1)
        if name in _JVM_SKIP:
            continue
        sl = line_number_at(cleaned, m.start())
        brace_idx = cleaned.find("{", m.end() - 1)
        el = find_matching_brace_line(cleaned, brace_idx) if brace_idx != -1 else sl
        enc = [cn for s, e, cn in class_ranges if s < sl <= e]
        parent = enc[-1] if enc else None
        qname = f"{parent}.{name}" if parent else name
        if qname in seen:
            continue
        seen.add(qname)
        res.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=qname,
                kind="method" if parent else "function",
                start_line=sl,
                end_line=el,
                parent_qualified_name=parent,
            )
        )
        if name.lower() == "main":
            res.is_entry_point = True
            res.entry_point_reason = f"Defines `{name}()` entry method"

    return res


def parse_go_source(rel_path: str, source: str) -> ParsedFileResult:
    res = ParsedFileResult(file_path=rel_path, language="go")
    cleaned = strip_comments_preserve_lines(source)
    for m in _GO_IMPORT_SINGLE_RE.finditer(source):
        res.imports.append(ParsedImport(module=m.group(1), line=line_number_at(source, m.start()), raw_statement=m.group(0).strip()))
    for block in _GO_IMPORT_BLOCK_RE.finditer(source):
        base_line = line_number_at(source, block.start())
        for im in _GO_IMPORT_LINE_RE.finditer(block.group(1)):
            ln = base_line + block.group(1).count("\n", 0, im.start())
            res.imports.append(ParsedImport(module=im.group(1), line=ln, raw_statement=f'import "{im.group(1)}"'))

    for m in _GO_TYPE_RE.finditer(cleaned):
        name = m.group(1)
        brace_idx = cleaned.find("{", m.end() - 1)
        sl = line_number_at(cleaned, m.start())
        el = find_matching_brace_line(cleaned, brace_idx) if brace_idx != -1 else sl
        res.symbols.append(ParsedSymbol(name=name, qualified_name=name, kind="class", start_line=sl, end_line=el))

    for m in _GO_FUNC_RE.finditer(cleaned):
        recv, name = m.group(1), m.group(2)
        brace_idx = cleaned.find("{", m.end())
        sl = line_number_at(cleaned, m.start())
        el = find_matching_brace_line(cleaned, brace_idx) if brace_idx != -1 else sl
        qname = f"{recv}.{name}" if recv else name
        res.symbols.append(
            ParsedSymbol(name=name, qualified_name=qname, kind="method" if recv else "function", start_line=sl, end_line=el, parent_qualified_name=recv)
        )
        if name == "main" and not recv:
            res.is_entry_point = True
            res.entry_point_reason = "Defines `func main()`"
    return res


def parse_rust_source(rel_path: str, source: str) -> ParsedFileResult:
    res = ParsedFileResult(file_path=rel_path, language="rust")
    cleaned = strip_comments_preserve_lines(source)
    for m in _RS_MOD_RE.finditer(cleaned):
        res.imports.append(ParsedImport(module=m.group(1), level=1, line=line_number_at(cleaned, m.start()), raw_statement=m.group(0).strip()))
    for m in _RS_USE_RE.finditer(cleaned):
        raw_use = m.group(1).strip()
        is_rel = raw_use.startswith(("crate::", "super::", "self::"))
        res.imports.append(ParsedImport(module=raw_use, level=1 if is_rel else 0, line=line_number_at(cleaned, m.start()), raw_statement=m.group(0).strip()))

    impl_ranges: list[tuple[int, int, str]] = []
    for m in _RS_IMPL_RE.finditer(cleaned):
        brace_idx = cleaned.find("{", m.end() - 1)
        if brace_idx != -1:
            impl_ranges.append((line_number_at(cleaned, m.start()), find_matching_brace_line(cleaned, brace_idx), m.group(1)))

    for m in _RS_TYPE_RE.finditer(cleaned):
        sl = line_number_at(cleaned, m.start())
        res.symbols.append(ParsedSymbol(name=m.group(2), qualified_name=m.group(2), kind="class", start_line=sl, end_line=sl))

    for m in _RS_FN_RE.finditer(cleaned):
        name = m.group(1)
        sl = line_number_at(cleaned, m.start())
        brace_idx = cleaned.find("{", m.end())
        el = find_matching_brace_line(cleaned, brace_idx) if brace_idx != -1 else sl
        enc = [cn for s, e, cn in impl_ranges if s < sl <= e]
        parent = enc[-1] if enc else None
        res.symbols.append(
            ParsedSymbol(
                name=name,
                qualified_name=f"{parent}::{name}" if parent else name,
                kind="method" if parent else "function",
                start_line=sl,
                end_line=el,
                parent_qualified_name=parent,
            )
        )
        if name == "main" and not parent:
            res.is_entry_point = True
            res.entry_point_reason = "Defines `fn main()`"
    if Path(rel_path).name == "lib.rs":
        res.is_entry_point = True
        res.entry_point_reason = "Rust library crate root (`lib.rs`)"
    return res


def parse_ruby_source(rel_path: str, source: str) -> ParsedFileResult:
    res = ParsedFileResult(file_path=rel_path, language="ruby")
    for m in _RB_REQ_RE.finditer(source):
        target = m.group(1)
        res.imports.append(
            ParsedImport(module=target, level=1 if "require_relative" in m.group(0) or target.startswith(".") else 0, line=line_number_at(source, m.start()), raw_statement=m.group(0).strip())
        )
    cleaned = strip_comments_preserve_lines(source, hash_comments=True)
    for m in _RB_CLASS_RE.finditer(cleaned):
        sl = line_number_at(cleaned, m.start())
        bases = [m.group(3).split("::")[-1]] if m.group(3) else []
        res.symbols.append(ParsedSymbol(name=m.group(2), qualified_name=m.group(2), kind="class", start_line=sl, end_line=sl, bases=bases))
    for m in _RB_DEF_RE.finditer(cleaned):
        sl = line_number_at(cleaned, m.start())
        res.symbols.append(ParsedSymbol(name=m.group(1), qualified_name=m.group(1), kind="function", start_line=sl, end_line=sl))
    return res


def parse_php_source(rel_path: str, source: str) -> ParsedFileResult:
    res = ParsedFileResult(file_path=rel_path, language="php")
    for m in _PHP_USE_RE.finditer(source):
        target = m.group(1)
        res.imports.append(ParsedImport(module=target, level=1 if target.endswith(".php") or target.startswith(".") else 0, line=line_number_at(source, m.start()), raw_statement=m.group(0).strip()))
    cleaned = strip_comments_preserve_lines(source, hash_comments=True)
    for m in _PHP_CLASS_RE.finditer(cleaned):
        sl = line_number_at(cleaned, m.start())
        bases = [m.group(3).split("\\")[-1]] if m.group(3) else []
        res.symbols.append(ParsedSymbol(name=m.group(2), qualified_name=m.group(2), kind="class", start_line=sl, end_line=sl, bases=bases))
    for m in _PHP_FN_RE.finditer(cleaned):
        sl = line_number_at(cleaned, m.start())
        res.symbols.append(ParsedSymbol(name=m.group(1), qualified_name=m.group(1), kind="function", start_line=sl, end_line=sl))
    return res


def parse_web_asset_source(rel_path: str, source: str, language: str) -> ParsedFileResult:
    res = ParsedFileResult(file_path=rel_path, language=language)
    pattern = _HTML_SRC_RE if language == "html" else _CSS_IMPORT_RE
    for m in pattern.finditer(source):
        ref = m.group(1).strip()
        if ref.startswith(("http://", "https://", "//", "data:", "#")):
            continue
        res.imports.append(ParsedImport(module=ref, level=1, line=line_number_at(source, m.start()), raw_statement=m.group(0).strip()[:120]))
    if language == "html" and Path(rel_path).name.lower() == "index.html":
        res.is_entry_point = True
        res.entry_point_reason = "Web entry page (`index.html`)"
    return res
