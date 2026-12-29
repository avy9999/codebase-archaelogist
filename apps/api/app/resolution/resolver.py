from __future__ import annotations

import posixpath
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from app.discovery.scanner import DiscoveredFile
from app.parsers.base import ParsedFileResult, ParsedImport

_STDLIB_MODULES: frozenset[str] = getattr(sys, "stdlib_module_names", frozenset())

_C_STDLIB_HEADERS: frozenset[str] = frozenset(
    {
        "algorithm", "array", "atomic", "bitset", "cassert", "cctype", "cerrno", "chrono", "climits",
        "cmath", "complex", "condition_variable", "cstddef", "cstdint", "cstdio", "cstdlib", "cstring",
        "ctime", "deque", "exception", "filesystem", "format", "forward_list", "fstream", "functional",
        "future", "initializer_list", "iomanip", "ios", "iosfwd", "iostream", "istream", "iterator",
        "limits", "list", "locale", "map", "memory", "mutex", "new", "numeric", "optional", "ostream",
        "queue", "random", "ranges", "ratio", "regex", "set", "shared_mutex", "span", "sstream", "stack",
        "stdexcept", "string", "string_view", "thread", "tuple", "type_traits", "typeindex", "typeinfo",
        "unordered_map", "unordered_set", "utility", "variant", "vector",
        "assert.h", "ctype.h", "errno.h", "float.h", "inttypes.h", "limits.h", "math.h", "signal.h",
        "stdarg.h", "stdbool.h", "stddef.h", "stdint.h", "stdio.h", "stdlib.h", "string.h", "time.h",
        "unistd.h", "fcntl.h", "pthread.h", "windows.h",
    }
)

_NODE_BUILTINS: frozenset[str] = frozenset(
    {
        "fs", "path", "http", "https", "url", "util", "os", "crypto", "stream", "events", "buffer",
        "child_process", "net", "dns", "tls", "zlib", "readline", "assert", "process", "querystring",
        "timers", "worker_threads", "perf_hooks",
    }
)

_JSTS_EXTENSIONS: tuple[str, ...] = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json")
_CLIKE_INCLUDE_DIRS: tuple[str, ...] = ("include", "inc", "headers", "src", "lib")
_GO_MOD_RE = re.compile(r'^\s*module\s+(\S+)', re.MULTILINE)


@dataclass(slots=True)
class ResolvedImport:
    source_file: str
    target_file: str | None
    external_package: str | None
    imported_module: str
    imported_names: list[str]
    line: int
    raw_statement: str
    resolution_status: str  # resolved_internal | external | stdlib | unresolved
    reason: str | None = None


@dataclass(slots=True)
class ResolvedInheritance:
    source_file: str
    child_qualified_name: str
    parent_name: str
    parent_file: str | None
    parent_qualified_name: str | None
    resolution_status: str  # resolved | unresolved


@dataclass(slots=True)
class ResolvedCall:
    source_file: str
    caller_qualified_name: str
    callee_file: str
    callee_qualified_name: str
    line: int


@dataclass(slots=True)
class ResolutionResult:
    imports: list[ResolvedImport] = field(default_factory=list)
    inheritances: list[ResolvedInheritance] = field(default_factory=list)
    calls: list[ResolvedCall] = field(default_factory=list)
    external_packages: list[str] = field(default_factory=list)
    stdlib_modules: list[str] = field(default_factory=list)


def _file_to_module_candidates(rel_path: str) -> list[str]:
    p = Path(rel_path)
    parts = list(p.with_suffix("").parts)
    if not parts:
        return []
    if parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts:
        return []
    candidates = [".".join(parts)]
    if parts[0] == "src" and len(parts) > 1:
        candidates.append(".".join(parts[1:]))
    return candidates


def _package_parts_for_file(rel_path: str) -> list[str]:
    p = Path(rel_path)
    parts = list(p.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        return parts[:-1]
    return parts[:-1]


def _resolve_relative_module(source_file: str, imp: ParsedImport) -> str:
    pkg_parts = _package_parts_for_file(source_file)
    up = max(imp.level - 1, 0)
    if up > len(pkg_parts):
        return ""
    base = pkg_parts[: len(pkg_parts) - up] if up > 0 else pkg_parts
    if imp.module:
        return ".".join([*base, *imp.module.split(".")])
    return ".".join(base)


def _norm_posix(path: str) -> str:
    return posixpath.normpath(path.replace("\\", "/")).lstrip("./")


def _extract_npm_package_name(spec: str) -> str:
    parts = spec.split("/")
    if spec.startswith("@") and len(parts) >= 2:
        return f"{parts[0]}/{parts[1]}"
    return parts[0]


def _read_go_module_name(workspace_root: Path | None) -> str | None:
    if not workspace_root:
        return None
    gomod = workspace_root / "go.mod"
    if not gomod.is_file():
        return None
    try:
        m = _GO_MOD_RE.search(gomod.read_text(encoding="utf-8", errors="replace"))
        return m.group(1).strip() if m else None
    except OSError:
        return None


def resolve_repository_relationships(
    discovered_files: list[DiscoveredFile],
    parsed_files: dict[str, ParsedFileResult],
    workspace_root: Path | None = None,
) -> ResolutionResult:
    """Resolve imports, #includes, inheritance, and conservative calls across supported languages."""
    all_file_paths: set[str] = {df.path for df in discovered_files}
    basename_to_files: dict[str, list[str]] = {}
    dir_to_files: dict[str, list[str]] = {}
    class_to_locations: dict[str, list[tuple[str, str]]] = {}  # short_name -> [(file_path, qname)]

    py_module_to_file: dict[str, str] = {}
    py_internal_roots: set[str] = set()

    file_to_symbols_by_name: dict[str, dict[str, list[str]]] = {}

    for df in discovered_files:
        basename = posixpath.basename(df.path)
        basename_to_files.setdefault(basename, []).append(df.path)
        parent = posixpath.dirname(df.path)
        dir_to_files.setdefault(parent, []).append(df.path)

        if df.language == "python":
            for mod in _file_to_module_candidates(df.path):
                py_module_to_file.setdefault(mod, df.path)
                root = mod.split(".", 1)[0]
                if root:
                    py_internal_roots.add(root)
            parts = Path(df.path).parts
            if len(parts) > 1:
                py_internal_roots.add(parts[0])

    for file_path, parsed in parsed_files.items():
        by_name: dict[str, list[str]] = {}
        for sym in parsed.symbols:
            by_name.setdefault(sym.name, []).append(sym.qualified_name)
            if sym.kind == "class":
                class_to_locations.setdefault(sym.name, []).append((file_path, sym.qualified_name))
        file_to_symbols_by_name[file_path] = by_name

    go_module = _read_go_module_name(workspace_root)

    result = ResolutionResult()
    external_set: set[str] = set()
    stdlib_set: set[str] = set()
    imported_name_map: dict[str, dict[str, tuple[str, str]]] = {}
    included_files_map: dict[str, list[str]] = {}

    def record_internal(file_path: str, target: str, imp: ParsedImport, module_label: str, name_alias: str | None = None) -> None:
        included_files_map.setdefault(file_path, []).append(target)
        if name_alias:
            imported_name_map.setdefault(file_path, {})[name_alias] = (target, name_alias)
        result.imports.append(
            ResolvedImport(
                source_file=file_path,
                target_file=target,
                external_package=None,
                imported_module=module_label,
                imported_names=[name_alias] if name_alias else imp.imported_names,
                line=imp.line,
                raw_statement=imp.raw_statement,
                resolution_status="resolved_internal",
            )
        )

    def resolve_clike_include(source_file: str, imp: ParsedImport) -> None:
        inc = imp.module.replace("\\", "/")
        src_dir = posixpath.dirname(source_file)
        candidates = [_norm_posix(posixpath.join(src_dir, inc)), _norm_posix(inc)]
        for inc_dir in _CLIKE_INCLUDE_DIRS:
            candidates.append(_norm_posix(posixpath.join(inc_dir, inc)))

        for cand in candidates:
            if cand in all_file_paths:
                record_internal(source_file, cand, imp, inc)
                return

        # Unique basename match inside repo for quoted includes
        if imp.level == 1:
            base = posixpath.basename(inc)
            matches = basename_to_files.get(base, [])
            if len(matches) == 1:
                record_internal(source_file, matches[0], imp, inc)
                return
            # Some C++ projects quote standard headers (e.g. `#include "iostream"`)
            if inc.lower() in _C_STDLIB_HEADERS or inc in _C_STDLIB_HEADERS:
                stdlib_set.add(inc)
                result.imports.append(
                    ResolvedImport(
                        source_file=source_file,
                        target_file=None,
                        external_package=inc,
                        imported_module=inc,
                        imported_names=[],
                        line=imp.line,
                        raw_statement=imp.raw_statement,
                        resolution_status="stdlib",
                    )
                )
                return
            result.imports.append(
                ResolvedImport(
                    source_file=source_file,
                    target_file=None,
                    external_package=None,
                    imported_module=inc,
                    imported_names=[],
                    line=imp.line,
                    raw_statement=imp.raw_statement,
                    resolution_status="unresolved",
                    reason=f"Header '{inc}' could not be located inside repository",
                )
            )
            return

        # Angle-bracket include: stdlib vs external library header
        if inc.lower() in _C_STDLIB_HEADERS or inc in _C_STDLIB_HEADERS:
            stdlib_set.add(inc)
            result.imports.append(
                ResolvedImport(
                    source_file=source_file,
                    target_file=None,
                    external_package=inc,
                    imported_module=inc,
                    imported_names=[],
                    line=imp.line,
                    raw_statement=imp.raw_statement,
                    resolution_status="stdlib",
                )
            )
        else:
            pkg = inc.split("/", 1)[0]
            external_set.add(pkg)
            result.imports.append(
                ResolvedImport(
                    source_file=source_file,
                    target_file=None,
                    external_package=pkg,
                    imported_module=inc,
                    imported_names=[],
                    line=imp.line,
                    raw_statement=imp.raw_statement,
                    resolution_status="external",
                )
            )

    def resolve_jsts_import(source_file: str, imp: ParsedImport) -> None:
        spec = imp.module.strip()
        if spec.startswith("node:") or spec in _NODE_BUILTINS:
            mod = spec.removeprefix("node:")
            stdlib_set.add(mod)
            result.imports.append(
                ResolvedImport(
                    source_file=source_file,
                    target_file=None,
                    external_package=mod,
                    imported_module=spec,
                    imported_names=[],
                    line=imp.line,
                    raw_statement=imp.raw_statement,
                    resolution_status="stdlib",
                )
            )
            return

        is_alias = spec.startswith(("@/", "~/"))
        if spec.startswith(".") or is_alias:
            src_dir = posixpath.dirname(source_file)
            base_raw = f"src/{spec[2:]}" if is_alias else posixpath.join(src_dir, spec)
            base = _norm_posix(base_raw)
            probes = [base]
            if base.endswith((".js", ".mjs", ".cjs")):
                stem = base.rsplit(".", 1)[0]
                probes.extend([stem + ".ts", stem + ".tsx", stem + ".jsx"])
            for ext in _JSTS_EXTENSIONS:
                probes.append(base + ext)
            for ext in _JSTS_EXTENSIONS:
                probes.append(f"{base}/index{ext}")

            for p in probes:
                if p in all_file_paths:
                    record_internal(source_file, p, imp, spec)
                    return

            result.imports.append(
                ResolvedImport(
                    source_file=source_file,
                    target_file=None,
                    external_package=None,
                    imported_module=spec,
                    imported_names=[],
                    line=imp.line,
                    raw_statement=imp.raw_statement,
                    resolution_status="unresolved",
                    reason=f"Relative module '{spec}' could not be resolved",
                )
            )
            return

        pkg = _extract_npm_package_name(spec)
        external_set.add(pkg)
        result.imports.append(
            ResolvedImport(
                source_file=source_file,
                target_file=None,
                external_package=pkg,
                imported_module=spec,
                imported_names=[],
                line=imp.line,
                raw_statement=imp.raw_statement,
                resolution_status="external",
            )
        )

    def resolve_go_import(source_file: str, imp: ParsedImport) -> None:
        spec = imp.module.strip()
        if go_module and spec.startswith(go_module):
            rel_dir = spec[len(go_module) :].strip("/")
            targets = dir_to_files.get(rel_dir, [])
            go_targets = [t for t in targets if t.endswith(".go") and not t.endswith("_test.go")]
            if go_targets:
                for t in go_targets[:4]:
                    record_internal(source_file, t, imp, spec)
                return
        if "." not in spec.split("/", 1)[0]:
            stdlib_set.add(spec)
            status = "stdlib"
        else:
            external_set.add("/".join(spec.split("/")[:3]))
            status = "external"
        result.imports.append(
            ResolvedImport(
                source_file=source_file,
                target_file=None,
                external_package=spec if status == "stdlib" else "/".join(spec.split("/")[:3]),
                imported_module=spec,
                imported_names=[],
                line=imp.line,
                raw_statement=imp.raw_statement,
                resolution_status=status,
            )
        )

    def resolve_rust_import(source_file: str, imp: ParsedImport) -> None:
        spec = imp.module.strip()
        src_dir = posixpath.dirname(source_file)
        if imp.raw_statement.lstrip().startswith(("mod ", "pub mod ", "pub(")):
            for cand in (
                _norm_posix(posixpath.join(src_dir, f"{spec}.rs")),
                _norm_posix(posixpath.join(src_dir, spec, "mod.rs")),
            ):
                if cand in all_file_paths:
                    record_internal(source_file, cand, imp, spec)
                    return
            return

        if spec.startswith(("crate::", "super::", "self::")):
            cleaned_path = spec.split("{", 1)[0].rstrip(":")
            if cleaned_path.startswith("crate::"):
                rel = cleaned_path[len("crate::") :].replace("::", "/")
                base_dir = "src"
            elif cleaned_path.startswith("self::"):
                rel = cleaned_path[len("self::") :].replace("::", "/")
                base_dir = src_dir
            else:
                rel = cleaned_path[len("super::") :].replace("::", "/")
                base_dir = posixpath.dirname(src_dir)
            parts = [p for p in rel.split("/") if p]
            for trim in range(len(parts)):
                sub = "/".join(parts[: len(parts) - trim])
                for cand in (_norm_posix(posixpath.join(base_dir, f"{sub}.rs")), _norm_posix(posixpath.join(base_dir, sub, "mod.rs"))):
                    if cand in all_file_paths:
                        record_internal(source_file, cand, imp, spec)
                        return
            return

        crate = spec.split("::", 1)[0].strip()
        if crate in ("std", "core", "alloc"):
            stdlib_set.add(crate)
            result.imports.append(
                ResolvedImport(source_file=source_file, target_file=None, external_package=crate, imported_module=spec, imported_names=[], line=imp.line, raw_statement=imp.raw_statement, resolution_status="stdlib")
            )
        elif crate:
            external_set.add(crate)
            result.imports.append(
                ResolvedImport(source_file=source_file, target_file=None, external_package=crate, imported_module=spec, imported_names=[], line=imp.line, raw_statement=imp.raw_statement, resolution_status="external")
            )

    def resolve_jvm_dotnet_import(source_file: str, imp: ParsedImport, language: str) -> None:
        spec = imp.module.strip().rstrip(";")
        if not spec:
            return
        ext_map = {"java": ".java", "kotlin": ".kt", "csharp": ".cs"}
        suffix = ext_map.get(language, "")
        as_path = spec.replace(".", "/") + suffix
        for fp in all_file_paths:
            if fp.endswith(as_path):
                record_internal(source_file, fp, imp, spec)
                return
        last_seg = spec.split(".")[-1]
        if last_seg != "*":
            locs = class_to_locations.get(last_seg, [])
            if len(locs) == 1:
                record_internal(source_file, locs[0][0], imp, spec, name_alias=last_seg)
                return

        if spec.startswith(("java.", "javax.", "kotlin.", "System.", "Microsoft.")):
            stdlib_set.add(spec.split(".", 1)[0])
            result.imports.append(
                ResolvedImport(source_file=source_file, target_file=None, external_package=spec.split(".", 1)[0], imported_module=spec, imported_names=[], line=imp.line, raw_statement=imp.raw_statement, resolution_status="stdlib")
            )
        else:
            root = ".".join(spec.split(".")[:2])
            external_set.add(root)
            result.imports.append(
                ResolvedImport(source_file=source_file, target_file=None, external_package=root, imported_module=spec, imported_names=[], line=imp.line, raw_statement=imp.raw_statement, resolution_status="external")
            )

    def resolve_relative_asset(source_file: str, imp: ParsedImport, extra_exts: tuple[str, ...] = ()) -> None:
        spec = imp.module.strip()
        src_dir = posixpath.dirname(source_file)
        base = _norm_posix(posixpath.join(src_dir, spec)) if not spec.startswith("/") else _norm_posix(spec.lstrip("/"))
        probes = [base, *[base + ext for ext in extra_exts]]
        for p in probes:
            if p in all_file_paths:
                record_internal(source_file, p, imp, spec)
                return
        if imp.level == 0 and spec:
            external_set.add(spec.split("/", 1)[0])
            result.imports.append(
                ResolvedImport(source_file=source_file, target_file=None, external_package=spec.split("/", 1)[0], imported_module=spec, imported_names=[], line=imp.line, raw_statement=imp.raw_statement, resolution_status="external")
            )

    for file_path, parsed in parsed_files.items():
        imported_name_map.setdefault(file_path, {})
        lang = parsed.language

        for imp in parsed.imports:
            if lang in ("c", "cpp"):
                resolve_clike_include(file_path, imp)
                continue
            if lang in ("javascript", "typescript"):
                resolve_jsts_import(file_path, imp)
                continue
            if lang == "go":
                resolve_go_import(file_path, imp)
                continue
            if lang == "rust":
                resolve_rust_import(file_path, imp)
                continue
            if lang in ("java", "kotlin", "csharp"):
                resolve_jvm_dotnet_import(file_path, imp, lang)
                continue
            if lang == "ruby":
                resolve_relative_asset(file_path, imp, extra_exts=(".rb",))
                continue
            if lang == "php":
                resolve_relative_asset(file_path, imp, extra_exts=(".php",))
                continue
            if lang in ("html", "css"):
                resolve_relative_asset(file_path, imp)
                continue

            # --- Python resolution (unchanged deterministic logic) ---
            if imp.level > 0:
                base_mod = _resolve_relative_module(file_path, imp)
                if not base_mod and not imp.module:
                    result.imports.append(
                        ResolvedImport(
                            source_file=file_path,
                            target_file=None,
                            external_package=None,
                            imported_module=("." * imp.level) + imp.module,
                            imported_names=imp.imported_names,
                            line=imp.line,
                            raw_statement=imp.raw_statement,
                            resolution_status="unresolved",
                            reason="Relative import escapes repository package root",
                        )
                    )
                    continue

                matched_any = False
                if imp.is_from and imp.imported_names and imp.imported_names != ["*"]:
                    for name in imp.imported_names:
                        sub_mod = f"{base_mod}.{name}" if base_mod else name
                        if sub_mod in py_module_to_file:
                            record_internal(file_path, py_module_to_file[sub_mod], imp, sub_mod)
                            matched_any = True
                            continue
                        if base_mod in py_module_to_file:
                            record_internal(file_path, py_module_to_file[base_mod], imp, base_mod, name_alias=name)
                            matched_any = True

                if not matched_any:
                    if base_mod in py_module_to_file:
                        record_internal(file_path, py_module_to_file[base_mod], imp, base_mod)
                    else:
                        result.imports.append(
                            ResolvedImport(
                                source_file=file_path,
                                target_file=None,
                                external_package=None,
                                imported_module=base_mod or ("." * imp.level) + imp.module,
                                imported_names=imp.imported_names,
                                line=imp.line,
                                raw_statement=imp.raw_statement,
                                resolution_status="unresolved",
                                reason="Relative target module was not found in repository",
                            )
                        )
                continue

            mod = imp.module
            root_pkg = mod.split(".", 1)[0] if mod else ""

            if imp.is_from and imp.imported_names and imp.imported_names != ["*"]:
                matched_sub = False
                for name in imp.imported_names:
                    sub_mod = f"{mod}.{name}" if mod else name
                    if sub_mod in py_module_to_file:
                        record_internal(file_path, py_module_to_file[sub_mod], imp, sub_mod)
                        matched_sub = True
                    elif mod in py_module_to_file:
                        record_internal(file_path, py_module_to_file[mod], imp, mod, name_alias=name)
                        matched_sub = True
                if matched_sub:
                    continue

            if mod in py_module_to_file:
                record_internal(file_path, py_module_to_file[mod], imp, mod)
            elif root_pkg in py_internal_roots and root_pkg not in _STDLIB_MODULES:
                result.imports.append(
                    ResolvedImport(
                        source_file=file_path,
                        target_file=None,
                        external_package=None,
                        imported_module=mod,
                        imported_names=imp.imported_names,
                        line=imp.line,
                        raw_statement=imp.raw_statement,
                        resolution_status="unresolved",
                        reason=f"Internal module '{mod}' could not be resolved to a repository file",
                    )
                )
            elif root_pkg in _STDLIB_MODULES:
                stdlib_set.add(root_pkg)
                result.imports.append(
                    ResolvedImport(
                        source_file=file_path,
                        target_file=None,
                        external_package=root_pkg,
                        imported_module=mod,
                        imported_names=imp.imported_names,
                        line=imp.line,
                        raw_statement=imp.raw_statement,
                        resolution_status="stdlib",
                    )
                )
            elif root_pkg:
                external_set.add(root_pkg)
                result.imports.append(
                    ResolvedImport(
                        source_file=file_path,
                        target_file=None,
                        external_package=root_pkg,
                        imported_module=mod,
                        imported_names=imp.imported_names,
                        line=imp.line,
                        raw_statement=imp.raw_statement,
                        resolution_status="external",
                    )
                )
            else:
                result.imports.append(
                    ResolvedImport(
                        source_file=file_path,
                        target_file=None,
                        external_package=None,
                        imported_module=mod,
                        imported_names=imp.imported_names,
                        line=imp.line,
                        raw_statement=imp.raw_statement,
                        resolution_status="unresolved",
                        reason="Empty import module name",
                    )
                )

    # Resolve inheritance relationships across local, imported, and included files
    for file_path, parsed in parsed_files.items():
        local_names = file_to_symbols_by_name.get(file_path, {})
        imp_map = imported_name_map.get(file_path, {})
        inc_files = included_files_map.get(file_path, [])
        for sym in parsed.symbols:
            if sym.kind != "class":
                continue
            for base in sym.bases:
                short_base = base.split(".")[-1].split("::")[-1]
                if short_base in local_names and len(local_names[short_base]) == 1:
                    result.inheritances.append(
                        ResolvedInheritance(file_path, sym.qualified_name, base, file_path, local_names[short_base][0], "resolved")
                    )
                elif short_base in imp_map:
                    tf, tname = imp_map[short_base]
                    cands = file_to_symbols_by_name.get(tf, {}).get(tname, [])
                    if len(cands) == 1:
                        result.inheritances.append(
                            ResolvedInheritance(file_path, sym.qualified_name, base, tf, cands[0], "resolved")
                        )
                else:
                    matched_inc = False
                    for tf in inc_files:
                        cands = file_to_symbols_by_name.get(tf, {}).get(short_base, [])
                        if len(cands) == 1:
                            result.inheritances.append(
                                ResolvedInheritance(file_path, sym.qualified_name, base, tf, cands[0], "resolved")
                            )
                            matched_inc = True
                            break
                    if not matched_inc and len(class_to_locations.get(short_base, [])) == 1:
                        tf, tq = class_to_locations[short_base][0]
                        if tf != file_path:
                            result.inheritances.append(
                                ResolvedInheritance(file_path, sym.qualified_name, base, tf, tq, "resolved")
                            )

    # Resolve conservative direct call relationships (intra-file, directly imported, or included header)
    seen_calls: set[tuple[str, str, str, str]] = set()
    for file_path, parsed in parsed_files.items():
        local_names = file_to_symbols_by_name.get(file_path, {})
        imp_map = imported_name_map.get(file_path, {})
        inc_files = included_files_map.get(file_path, [])
        for call in parsed.calls:
            if not call.caller_qualified_name or "." in call.callee_name:
                continue
            callee = call.callee_name
            target_file: str | None = None
            target_qname: str | None = None
            if callee in local_names and len(local_names[callee]) == 1:
                candidate = local_names[callee][0]
                if candidate != call.caller_qualified_name:
                    target_file = file_path
                    target_qname = candidate
            elif callee in imp_map:
                tf, tname = imp_map[callee]
                cands = file_to_symbols_by_name.get(tf, {}).get(tname, [])
                if len(cands) == 1:
                    target_file = tf
                    target_qname = cands[0]
            else:
                for tf in inc_files:
                    cands = file_to_symbols_by_name.get(tf, {}).get(callee, [])
                    if len(cands) == 1:
                        target_file = tf
                        target_qname = cands[0]
                        break

            if target_file and target_qname:
                key = (file_path, call.caller_qualified_name, target_file, target_qname)
                if key not in seen_calls:
                    seen_calls.add(key)
                    result.calls.append(
                        ResolvedCall(file_path, call.caller_qualified_name, target_file, target_qname, call.line)
                    )

    result.external_packages = sorted(external_set)
    result.stdlib_modules = sorted(stdlib_set)
    return result
