from __future__ import annotations

from pathlib import Path

from app.pipeline import analyze_workspace_directory


def test_cpp_project_extracts_includes_classes_methods_and_edges(tmp_path: Path) -> None:
    (tmp_path / "include").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "include" / "base.h").write_text(
        """
#pragma once
class Piece {
public:
    virtual int value() const;
};
""",
        encoding="utf-8",
    )
    (tmp_path / "include" / "engine.h").write_text(
        """
#pragma once
#include <vector>
#include "base.h"
class Engine : public Piece {
public:
    int search(int depth);
};
""",
        encoding="utf-8",
    )
    (tmp_path / "src" / "engine.cpp").write_text(
        """
#include "engine.h"
#include "missing_header.h"
int Engine::search(int depth) {
    return depth * 2;
}
""",
        encoding="utf-8",
    )
    (tmp_path / "src" / "main.cpp").write_text(
        """
#include "engine.h"
int main() {
    Engine e;
    return e.search(3);
}
""",
        encoding="utf-8",
    )

    snap, insights, langs = analyze_workspace_directory("cpp_repo", "cpp_demo", tmp_path)
    lang_names = {l["language"] for l in langs}
    assert "c" in lang_names or "cpp" in lang_names

    class_names = {n["label"] for n in snap["nodes"] if n["node_type"] == "class"}
    assert "Piece" in class_names
    assert "Engine" in class_names

    func_names = {n["label"] for n in snap["nodes"] if n["node_type"] in ("function", "method")}
    assert "main" in func_names
    assert "search" in func_names

    # Internal header edges resolved
    assert insights["summary"]["internal_import_edges"] >= 3
    # Unresolved quoted header tracked explicitly
    assert any(u["module"] == "missing_header.h" for u in insights["unresolved_imports"])
    # Inheritance resolved across headers
    assert any(e["relationship_type"] == "inherits" for e in snap["edges"])
    # main.cpp detected as entry point
    assert any(ep["path"] == "src/main.cpp" for ep in insights["entry_points"])


def test_jsts_project_extracts_imports_exports_classes_and_functions(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "utils.ts").write_text(
        """
export function formatName(name: string): string {
    return name.trim();
}
""",
        encoding="utf-8",
    )
    (tmp_path / "src" / "app.ts").write_text(
        """
import { formatName } from './utils';
import React from 'react';
export class AppService {
    run() {
        return formatName('hi');
    }
}
export const startApp = async () => {
    return new AppService().run();
};
""",
        encoding="utf-8",
    )

    snap, insights, langs = analyze_workspace_directory("ts_repo", "ts_demo", tmp_path)
    assert langs[0]["language"] == "typescript"
    assert insights["summary"]["internal_import_edges"] == 1
    assert any(p["name"] == "react" for p in insights["external_packages"])
    labels = {n["label"] for n in snap["nodes"]}
    assert {"formatName", "AppService", "run", "startApp"}.issubset(labels)


def test_go_and_rust_projects_parse_cleanly(tmp_path: Path) -> None:
    go_dir = tmp_path / "go_proj"
    (go_dir / "pkg").mkdir(parents=True)
    (go_dir / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
    (go_dir / "pkg" / "math.go").write_text("package pkg\nfunc Add(a, b int) int { return a + b }\n", encoding="utf-8")
    (go_dir / "main.go").write_text(
        'package main\nimport (\n\t"fmt"\n\t"example.com/demo/pkg"\n)\nfunc main() { fmt.Println(pkg.Add(1, 2)) }\n',
        encoding="utf-8",
    )
    snap_go, ins_go, _ = analyze_workspace_directory("go_repo", "go_demo", go_dir)
    assert ins_go["summary"]["internal_import_edges"] == 1
    assert any(ep["path"] == "main.go" for ep in ins_go["entry_points"])
    assert any(n["label"] == "Add" for n in snap_go["nodes"])

    rs_dir = tmp_path / "rs_proj"
    (rs_dir / "src").mkdir(parents=True)
    (rs_dir / "src" / "helper.rs").write_text("pub struct Calc;\npub fn compute() -> i32 { 42 }\n", encoding="utf-8")
    (rs_dir / "src" / "main.rs").write_text("mod helper;\nfn main() { helper::compute(); }\n", encoding="utf-8")
    snap_rs, ins_rs, _ = analyze_workspace_directory("rs_repo", "rs_demo", rs_dir)
    assert ins_rs["summary"]["internal_import_edges"] == 1
    assert any(ep["path"] == "src/main.rs" for ep in ins_rs["entry_points"])
    assert any(n["label"] == "Calc" for n in snap_rs["nodes"])
