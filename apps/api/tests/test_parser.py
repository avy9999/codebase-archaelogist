from __future__ import annotations

from pathlib import Path

from app.discovery.scanner import discover_files
from app.parsers.python.parser import parse_python_source


def test_detects_classes_functions_methods_and_line_ranges() -> None:
    source = '''
class Greeter:
    """Simple greeter."""

    def __init__(self, name: str) -> None:
        self.name = name

    async def greet(self) -> str:
        return helper(self.name)


def helper(value: str) -> str:
    return value.upper()
'''
    parsed = parse_python_source("pkg/greeter.py", source)
    assert parsed.parse_error is None
    by_name = {s.name: s for s in parsed.symbols}
    assert set(by_name.keys()) == {"Greeter", "__init__", "greet", "helper"}

    cls = by_name["Greeter"]
    assert cls.kind == "class"
    assert cls.start_line == 2
    assert cls.end_line == 9
    assert cls.docstring_summary == "Simple greeter."

    method = by_name["greet"]
    assert method.kind == "method"
    assert method.is_async is True
    assert method.parent_qualified_name == cls.qualified_name
    assert method.start_line == 8

    fn = by_name["helper"]
    assert fn.kind == "function"
    assert fn.parent_qualified_name is None
    assert fn.start_line == 12


def test_detects_standard_and_relative_imports() -> None:
    source = """
import os
import json as j
from .base import BaseModel
from ..config import Settings
"""
    parsed = parse_python_source("app/models/user.py", source)
    assert len(parsed.imports) == 4
    assert parsed.imports[0].module == "os"
    assert parsed.imports[0].level == 0
    assert parsed.imports[2].module == "base"
    assert parsed.imports[2].level == 1
    assert parsed.imports[2].imported_names == ["BaseModel"]
    assert parsed.imports[3].module == "config"
    assert parsed.imports[3].level == 2


def test_detects_entry_point_main_guard() -> None:
    source = """
if __name__ == "__main__":
    print("hello")
"""
    parsed = parse_python_source("runner.py", source)
    assert parsed.is_entry_point is True
    assert parsed.entry_point_reason is not None


def test_handles_syntax_errors_without_crashing() -> None:
    source = "def broken(x:\n    return x\n"
    parsed = parse_python_source("broken.py", source)
    assert parsed.parse_error is not None
    assert "SyntaxError" in parsed.parse_error
    assert parsed.symbols == []


def test_discovery_skips_ignored_dirs_and_binary_files(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "app.cpython-313.pyc").write_bytes(b"\x00\x01\x02")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dep.js").write_text("export default 1;", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    (tmp_path / "weird.dat").write_bytes(b"abc\x00def")

    res = discover_files(tmp_path)
    paths = [f.path for f in res.files]
    assert paths == ["app.py"]
    assert res.skipped_binary_or_large >= 2
