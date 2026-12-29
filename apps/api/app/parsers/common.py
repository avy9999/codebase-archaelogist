"""Comment-stripping, string-preserving, and brace-matching helpers for deterministic static parsers."""
from __future__ import annotations

import re


def strip_comments_preserve_lines(source: str, *, hash_comments: bool = False) -> str:
    """Replace comments and string literal bodies with spaces while keeping exact line numbers."""
    out: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        # Block comment /* ... */
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if source[i] == "\n" else " ")
                i += 1
            continue

        # Line comment //
        if ch == "/" and nxt == "/":
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue

        # Hash line comment (#) for Ruby / PHP
        if hash_comments and ch == "#":
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue

        # Double/single/backtick strings (keep quotes, mask contents to prevent false matches)
        if ch in ('"', "'", "`"):
            quote = ch
            out.append(quote)
            i += 1
            while i < n:
                c = source[i]
                if c == "\\" and i + 1 < n:
                    out.append(" ")
                    out.append("\n" if source[i + 1] == "\n" else " ")
                    i += 2
                    continue
                if c == quote:
                    out.append(quote)
                    i += 1
                    break
                if c == "\n" and quote != "`":
                    out.append("\n")
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def find_matching_brace_line(text: str, open_brace_index: int) -> int:
    """Given the index of '{' in comment-stripped text, return the 1-based line of matching '}'."""
    depth = 0
    for idx in range(open_brace_index, len(text)):
        c = text[idx]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text.count("\n", 0, idx) + 1
    return text.count("\n", 0, len(text)) + 1


def line_number_at(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def extract_brace_blocks(cleaned: str, pattern: re.Pattern[str]) -> list[tuple[re.Match[str], int, int]]:
    """Find declarations matching `pattern` ending in '{' and compute (start_line, end_line)."""
    results = []
    for m in pattern.finditer(cleaned):
        brace_idx = cleaned.find("{", m.end() - 1)
        if brace_idx == -1:
            continue
        start_line = line_number_at(cleaned, m.start())
        end_line = find_matching_brace_line(cleaned, brace_idx)
        results.append((m, start_line, end_line))
    return results
