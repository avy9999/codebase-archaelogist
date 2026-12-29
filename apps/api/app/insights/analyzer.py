from __future__ import annotations

from typing import Any

import networkx as nx


def _build_internal_file_digraph(snapshot: dict[str, Any]) -> tuple[nx.DiGraph, dict[str, dict[str, Any]]]:
    nodes_by_id = {n["id"]: n for n in snapshot.get("nodes", [])}
    g = nx.DiGraph()
    for nid, n in nodes_by_id.items():
        if n["node_type"] == "file":
            g.add_node(nid, path=n.get("path") or n["label"])

    for e in snapshot.get("edges", []):
        if e["relationship_type"] == "imports" and e.get("resolution_status") == "resolved_internal":
            if e["source"] in g and e["target"] in g:
                g.add_edge(e["source"], e["target"])
    return g, nodes_by_id


def compute_repository_insights(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Compute practical maintenance insights from the static dependency graph."""
    g, nodes_by_id = _build_internal_file_digraph(snapshot)

    file_nodes = [n for n in nodes_by_id.values() if n["node_type"] == "file"]
    symbol_nodes = [n for n in nodes_by_id.values() if n["node_type"] in ("class", "function", "method")]
    external_nodes = [n for n in nodes_by_id.values() if n["node_type"] == "external"]
    edges = snapshot.get("edges", [])

    # External import counts per file
    ext_out_count: dict[str, int] = {}
    for e in edges:
        if e["relationship_type"] == "imports" and e.get("resolution_status") == "external":
            ext_out_count[e["source"]] = ext_out_count.get(e["source"], 0) + 1

    # Most imported (highly depended on) internal files
    most_imported = sorted(
        (
            {
                "node_id": nid,
                "path": n.get("path") or n["label"],
                "label": n["label"],
                "language": n.get("language"),
                "count": g.in_degree(nid),
            }
            for nid, n in ((nid, nodes_by_id[nid]) for nid in g.nodes)
            if g.in_degree(nid) > 0
        ),
        key=lambda x: (-x["count"], x["path"]),
    )[:15]

    # Files with highest outbound dependencies (internal + external)
    highest_dependencies = sorted(
        (
            {
                "node_id": nid,
                "path": n.get("path") or n["label"],
                "label": n["label"],
                "language": n.get("language"),
                "internal_count": g.out_degree(nid),
                "external_count": ext_out_count.get(nid, 0),
                "count": g.out_degree(nid) + ext_out_count.get(nid, 0),
            }
            for nid, n in ((nid, nodes_by_id[nid]) for nid in g.nodes)
            if (g.out_degree(nid) + ext_out_count.get(nid, 0)) > 0
        ),
        key=lambda x: (-x["count"], x["path"]),
    )[:15]

    # Isolated source files (no internal or external import/include relationships detected)
    _source_langs = {
        "python", "c", "cpp", "javascript", "typescript",
        "java", "kotlin", "csharp", "go", "rust", "ruby", "php",
    }
    isolated_files = sorted(
        (
            {
                "node_id": n["id"],
                "path": n.get("path") or n["label"],
                "label": n["label"],
                "language": n.get("language"),
                "file_type": n.get("file_type"),
                "line_count": n.get("line_count") or 0,
            }
            for n in file_nodes
            if n.get("language") in _source_langs
            and g.in_degree(n["id"]) == 0
            and g.out_degree(n["id"]) == 0
            and ext_out_count.get(n["id"], 0) == 0
        ),
        key=lambda x: x["path"],
    )

    # Circular import groups (strongly connected components of size >= 2)
    circular_groups: list[dict[str, Any]] = []
    for scc in nx.strongly_connected_components(g):
        if len(scc) >= 2:
            members = sorted(
                (
                    {
                        "node_id": nid,
                        "path": nodes_by_id[nid].get("path") or nodes_by_id[nid]["label"],
                        "label": nodes_by_id[nid]["label"],
                    }
                    for nid in scc
                ),
                key=lambda x: x["path"],
            )
            circular_groups.append({"size": len(members), "files": members})
    circular_groups.sort(key=lambda x: (-x["size"], x["files"][0]["path"]))

    # Largest files by line count
    largest_files = sorted(
        (
            {
                "node_id": n["id"],
                "path": n.get("path") or n["label"],
                "label": n["label"],
                "language": n.get("language"),
                "line_count": n.get("line_count") or 0,
            }
            for n in file_nodes
        ),
        key=lambda x: (-x["line_count"], x["path"]),
    )[:15]

    # Candidate entry points
    entry_points = sorted(
        (
            {
                "node_id": n["id"],
                "path": n.get("path") or n["label"],
                "label": n["label"],
                "reason": n.get("entry_point_reason") or "Detected entry point",
            }
            for n in file_nodes
            if n.get("is_entry_point")
        ),
        key=lambda x: x["path"],
    )

    # Parse errors
    parse_errors = sorted(
        (
            {
                "node_id": n["id"],
                "path": n.get("path") or n["label"],
                "error": n["parse_error"],
            }
            for n in file_nodes
            if n.get("parse_error")
        ),
        key=lambda x: x["path"],
    )

    # External packages usage count
    ext_usage: list[dict[str, Any]] = []
    for en in external_nodes:
        importers = sum(
            1 for e in edges if e["relationship_type"] == "imports" and e["target"] == en["id"]
        )
        ext_usage.append(
            {
                "node_id": en["id"],
                "name": en["label"],
                "imported_by_count": importers,
            }
        )
    ext_usage.sort(key=lambda x: (-x["imported_by_count"], x["name"]))

    unresolved_imports = snapshot.get("unresolved_imports", [])

    return {
        "summary": {
            "total_files": len(file_nodes),
            "python_files": sum(1 for n in file_nodes if n.get("language") == "python"),
            "total_symbols": len(symbol_nodes),
            "total_classes": sum(1 for n in symbol_nodes if n["node_type"] == "class"),
            "total_functions": sum(1 for n in symbol_nodes if n["node_type"] == "function"),
            "total_methods": sum(1 for n in symbol_nodes if n["node_type"] == "method"),
            "total_relationships": len(edges),
            "internal_import_edges": g.number_of_edges(),
            "external_packages_count": len(external_nodes),
            "circular_groups_count": len(circular_groups),
            "unresolved_imports_count": len(unresolved_imports),
            "parse_errors_count": len(parse_errors),
        },
        "most_imported_files": most_imported,
        "highest_dependency_files": highest_dependencies,
        "isolated_files": isolated_files,
        "circular_import_groups": circular_groups,
        "unresolved_imports": unresolved_imports,
        "largest_files": largest_files,
        "entry_points": entry_points,
        "parse_errors": parse_errors,
        "external_packages": ext_usage,
        "methodology_note": (
            "All metrics are derived deterministically from static AST imports and syntax trees. "
            "An isolated file may still be loaded dynamically, by CLI entry points, or by tests. "
            "A highly depended-on file is imported by many modules; it is not necessarily fragile."
        ),
    }


def compute_node_impact(snapshot: dict[str, Any], node_id: str) -> dict[str, Any]:
    """Compute direct and transitive dependants and dependencies for a file or symbol node."""
    nodes_by_id = {n["id"]: n for n in snapshot.get("nodes", [])}
    node = nodes_by_id.get(node_id)
    if not node:
        raise KeyError(f"Node '{node_id}' not found.")

    # If a symbol is selected, analyze impact on its containing file as the primary graph scope
    analysis_node = node
    if node["node_type"] in ("class", "function", "method") and node.get("file_id") in nodes_by_id:
        analysis_node = nodes_by_id[node["file_id"]]

    g, _ = _build_internal_file_digraph(snapshot)
    aid = analysis_node["id"]

    def fmt_list(node_ids: set[str] | list[str]) -> list[dict[str, Any]]:
        return sorted(
            (
                {
                    "node_id": nid,
                    "label": nodes_by_id[nid]["label"],
                    "path": nodes_by_id[nid].get("path"),
                    "node_type": nodes_by_id[nid]["node_type"],
                    "language": nodes_by_id[nid].get("language"),
                }
                for nid in node_ids
                if nid in nodes_by_id
            ),
            key=lambda x: (x["path"] or x["label"]),
        )

    if aid in g:
        # Incoming edges: files that import `aid` (dependants)
        direct_dependants = set(g.predecessors(aid))
        all_dependants = nx.ancestors(g, aid)
        transitive_dependants = all_dependants - direct_dependants

        # Outgoing edges: files imported by `aid` (dependencies)
        direct_dependencies = set(g.successors(aid))
        all_dependencies = nx.descendants(g, aid)
        transitive_dependencies = all_dependencies - direct_dependencies
    else:
        direct_dependants = set()
        transitive_dependants = set()
        direct_dependencies = set()
        transitive_dependencies = set()

    # External dependencies directly imported by this file
    external_deps = [
        e["target"]
        for e in snapshot.get("edges", [])
        if e["relationship_type"] == "imports"
        and e["source"] == aid
        and e.get("resolution_status") == "external"
    ]

    # Shortest chain explanations (up to 5 examples) for transitive dependants
    chains: list[list[str]] = []
    for dep_id in sorted(transitive_dependants)[:5]:
        try:
            shortest = nx.shortest_path(g, source=dep_id, target=aid)
            chains.append([nodes_by_id[n].get("path") or nodes_by_id[n]["label"] for n in shortest])
        except nx.NetworkXNoPath:
            continue

    return {
        "node_id": node_id,
        "scoped_to_file_id": aid,
        "scoped_to_path": analysis_node.get("path") or analysis_node["label"],
        "direct_dependants": fmt_list(direct_dependants),
        "transitive_dependants": fmt_list(transitive_dependants),
        "direct_dependencies": fmt_list(direct_dependencies),
        "transitive_dependencies": fmt_list(transitive_dependencies),
        "external_dependencies": fmt_list(set(external_deps)),
        "example_chains": chains,
        "disclaimer": (
            "Static approximation based on resolvable import statements. "
            "It does not guarantee that every listed file will break upon modification, "
            "nor does it capture dynamic imports, reflection, or runtime configuration."
        ),
    }
