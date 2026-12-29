from __future__ import annotations

import ast
from pathlib import Path

from app.parsers.base import ParsedCall, ParsedFileResult, ParsedImport, ParsedSymbol

_ENTRY_FILENAMES = frozenset(
    {
        "main.py",
        "app.py",
        "cli.py",
        "manage.py",
        "__main__.py",
        "wsgi.py",
        "asgi.py",
        "server.py",
    }
)

_FRAMEWORK_APP_FACTORIES = frozenset({"FastAPI", "Flask", "Starlette", "Sanic", "Bottle", "Django", "Typer", "Click"})


def _expr_to_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _expr_to_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if isinstance(node, ast.Subscript):
        return _expr_to_name(node.value)
    return None


def _docstring_summary(node: ast.AST) -> str | None:
    if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    doc = ast.get_docstring(node)
    if not doc:
        return None
    first_line = doc.strip().splitlines()[0].strip()
    return first_line[:160] if first_line else None


def _module_prefix_from_path(rel_path: str) -> str:
    p = Path(rel_path)
    parts = list(p.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


class _PythonASTVisitor(ast.NodeVisitor):
    def __init__(self, module_prefix: str) -> None:
        self.module_prefix = module_prefix
        self.symbols: list[ParsedSymbol] = []
        self.imports: list[ParsedImport] = []
        self.calls: list[ParsedCall] = []
        self._scope_stack: list[tuple[str, str]] = []  # (qualified_name, kind)
        self.has_main_guard = False
        self.has_framework_app = False
        self.framework_app_name: str | None = None

    def _qualify(self, name: str) -> str:
        if self._scope_stack:
            return f"{self._scope_stack[-1][0]}.{name}"
        return f"{self.module_prefix}.{name}" if self.module_prefix else name

    def _current_callable(self) -> str | None:
        for qname, kind in reversed(self._scope_stack):
            if kind in ("function", "method"):
                return qname
        return None

    def _current_class_parent(self) -> str | None:
        if self._scope_stack and self._scope_stack[-1][1] == "class":
            return self._scope_stack[-1][0]
        return None

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(
                ParsedImport(
                    module=alias.name,
                    imported_names=[alias.asname or alias.name.split(".")[-1]],
                    level=0,
                    is_from=False,
                    line=node.lineno,
                    raw_statement=f"import {alias.name}" + (f" as {alias.asname}" if alias.asname else ""),
                )
            )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        dots = "." * (node.level or 0)
        names = [alias.name for alias in node.names]
        raw = f"from {dots}{mod} import {', '.join(names)}"
        self.imports.append(
            ParsedImport(
                module=mod,
                imported_names=names,
                level=node.level or 0,
                is_from=True,
                line=node.lineno,
                raw_statement=raw,
            )
        )

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        qname = self._qualify(node.name)
        parent = self._scope_stack[-1][0] if self._scope_stack else None
        bases = [name for b in node.bases if (name := _expr_to_name(b))]
        self.symbols.append(
            ParsedSymbol(
                name=node.name,
                qualified_name=qname,
                kind="class",
                start_line=node.lineno,
                end_line=node.end_lineno or node.lineno,
                parent_qualified_name=parent,
                bases=bases,
                docstring_summary=_docstring_summary(node),
            )
        )
        self._scope_stack.append((qname, "class"))
        for child in node.body:
            self.visit(child)
        self._scope_stack.pop()

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        parent_class = self._current_class_parent()
        kind = "method" if parent_class is not None else "function"
        qname = self._qualify(node.name)
        parent = self._scope_stack[-1][0] if self._scope_stack else None
        self.symbols.append(
            ParsedSymbol(
                name=node.name,
                qualified_name=qname,
                kind=kind,
                start_line=node.lineno,
                end_line=node.end_lineno or node.lineno,
                parent_qualified_name=parent,
                is_async=isinstance(node, ast.AsyncFunctionDef),
                docstring_summary=_docstring_summary(node),
            )
        )
        self._scope_stack.append((qname, kind))
        for child in node.body:
            self.visit(child)
        self._scope_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_func(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_func(node)

    def visit_If(self, node: ast.If) -> None:
        # Detect `if __name__ == "__main__":`
        test = node.test
        if (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == "__name__"
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq)
            and len(test.comparators) == 1
            and isinstance(test.comparators[0], ast.Constant)
            and test.comparators[0].value == "__main__"
        ):
            self.has_main_guard = True
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> None:
        # Detect top-level framework entry objects like `app = FastAPI(...)`
        if not self._scope_stack and isinstance(node.value, ast.Call):
            callee = _expr_to_name(node.value.func)
            if callee and callee.split(".")[-1] in _FRAMEWORK_APP_FACTORIES:
                self.has_framework_app = True
                self.framework_app_name = callee.split(".")[-1]
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        callee = _expr_to_name(node.func)
        if callee:
            self.calls.append(
                ParsedCall(
                    caller_qualified_name=self._current_callable(),
                    callee_name=callee,
                    line=node.lineno,
                )
            )
        self.generic_visit(node)


def parse_python_source(rel_path: str, source: str) -> ParsedFileResult:
    """Parse Python source text using the built-in ast module (never executes code)."""
    result = ParsedFileResult(file_path=rel_path, language="python")
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        line = exc.lineno or 1
        result.parse_error = f"SyntaxError at line {line}: {exc.msg}"
        return result
    except ValueError as exc:
        result.parse_error = f"Parse error: {exc}"
        return result

    module_prefix = _module_prefix_from_path(rel_path)
    visitor = _PythonASTVisitor(module_prefix=module_prefix)
    visitor.visit(tree)

    result.symbols = visitor.symbols
    result.imports = visitor.imports
    result.calls = visitor.calls

    file_name = Path(rel_path).name
    if visitor.has_main_guard:
        result.is_entry_point = True
        result.entry_point_reason = 'Contains `if __name__ == "__main__":` guard'
    elif visitor.has_framework_app:
        result.is_entry_point = True
        result.entry_point_reason = f"Instantiates {visitor.framework_app_name} application object"
    elif file_name in _ENTRY_FILENAMES and not rel_path.startswith("tests/"):
        result.is_entry_point = True
        result.entry_point_reason = f"Matches common entry filename `{file_name}`"

    return result


def parse_python_file(workspace_root: Path, rel_path: str) -> ParsedFileResult:
    fpath = workspace_root / Path(rel_path)
    try:
        source = fpath.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return ParsedFileResult(
            file_path=rel_path,
            language="python",
            parse_error=f"Could not read file: {exc}",
        )
    return parse_python_source(rel_path, source)
