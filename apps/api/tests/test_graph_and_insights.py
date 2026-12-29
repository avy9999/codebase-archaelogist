from __future__ import annotations

import json
from pathlib import Path

from app.graph.builder import query_graph_view
from app.insights.analyzer import compute_node_impact
from app.pipeline import analyze_workspace_directory

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_DIR = REPO_ROOT / "fixtures" / "small_python_project"
EXPECTED_PATH = REPO_ROOT / "fixtures" / "expected_results" / "small_python_project.json"


def _analyze_fixture():
    return analyze_workspace_directory("fixture_test_id", "small_python_project", FIXTURE_DIR)


def test_fixture_matches_expected_ground_truth() -> None:
    expected = json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))
    snapshot, insights, langs = _analyze_fixture()

    summary = insights["summary"]
    assert summary["python_files"] == expected["python_files"]
    assert summary["total_files"] == expected["total_files"]
    assert langs[0]["language"] == "python"

    class_names = {n["label"] for n in snapshot["nodes"] if n["node_type"] == "class"}
    for cls in expected["expected_classes"]:
        assert cls in class_names

    entry_paths = [e["path"] for e in insights["entry_points"]]
    assert expected["expected_entry_points"] == entry_paths

    isolated_paths = [f["path"] for f in insights["isolated_files"]]
    for iso in expected["expected_isolated_files"]:
        assert iso in isolated_paths

    circular_paths = [[f["path"] for f in g["files"]] for g in insights["circular_import_groups"]]
    assert circular_paths == expected["expected_circular_groups"]

    unresolved = [
        {"source_file": u["source_file"], "module": u["module"]}
        for u in insights["unresolved_imports"]
    ]
    assert unresolved == expected["expected_unresolved_imports"]

    parse_error_paths = [e["path"] for e in insights["parse_errors"]]
    assert parse_error_paths == expected["expected_parse_error_files"]

    ext_names = {e["name"] for e in insights["external_packages"]}
    for pkg in expected["expected_external_packages"]:
        assert pkg in ext_names


def test_every_edge_references_valid_nodes_and_import_direction_is_correct() -> None:
    snapshot, _insights, _ = _analyze_fixture()
    node_ids = {n["id"] for n in snapshot["nodes"]}
    path_to_id = {n["path"]: n["id"] for n in snapshot["nodes"] if n["node_type"] == "file"}

    for e in snapshot["edges"]:
        assert e["source"] in node_ids
        assert e["target"] in node_ids

    # app/main.py imports app/config.py -> edge main.py -> config.py
    import_pairs = {
        (e["source"], e["target"])
        for e in snapshot["edges"]
        if e["relationship_type"] == "imports"
    }
    assert (path_to_id["app/main.py"], path_to_id["app/config.py"]) in import_pairs
    assert (path_to_id["app/models/user.py"], path_to_id["app/models/base.py"]) in import_pairs


def test_contains_hierarchy_and_views() -> None:
    snapshot, _insights, _ = _analyze_fixture()
    dir_view = query_graph_view(snapshot, view="directory")
    assert all(e["relationship_type"] == "contains" for e in dir_view["edges"])
    assert any(n["node_type"] == "repository" for n in dir_view["nodes"])

    file_view = query_graph_view(snapshot, view="file", include_external=False)
    assert all(n["node_type"] == "file" for n in file_view["nodes"])
    assert file_view["meta"]["filters_active"] is True

    sym_view = query_graph_view(snapshot, view="symbol")
    assert any(n["node_type"] == "class" for n in sym_view["nodes"])
    assert any(e["relationship_type"] == "inherits" for e in sym_view["edges"])
    assert any(e["relationship_type"] == "calls" for e in sym_view["edges"])


def test_direct_and_transitive_impact_analysis() -> None:
    snapshot, _insights, _ = _analyze_fixture()
    path_to_id = {n["path"]: n["id"] for n in snapshot["nodes"] if n["node_type"] == "file"}

    # Changing app/models/base.py directly affects user.py and order.py, transitively affects main.py and order_service.py
    impact = compute_node_impact(snapshot, path_to_id["app/models/base.py"])
    direct_deps = {x["path"] for x in impact["direct_dependants"]}
    trans_deps = {x["path"] for x in impact["transitive_dependants"]}

    assert "app/models/user.py" in direct_deps
    assert "app/models/order.py" in direct_deps
    assert "app/services/order_service.py" in trans_deps
    assert "app/main.py" in trans_deps
    assert "static approximation" in impact["disclaimer"].lower()


def test_stable_deterministic_node_ids() -> None:
    snap1, _, _ = _analyze_fixture()
    snap2, _, _ = _analyze_fixture()
    ids1 = sorted(n["id"] for n in snap1["nodes"])
    ids2 = sorted(n["id"] for n in snap2["nodes"])
    assert ids1 == ids2
