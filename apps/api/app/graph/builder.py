from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import networkx as nx

from app.discovery.scanner import DiscoveredFile
from app.parsers.base import ParsedFileResult
from app.resolution.resolver import ResolutionResult


def stable_node_id(repo_id: str, node_type: str, key: str) -> str:
    """Return a deterministic, stable node ID that persists across view changes and re-runs."""
    digest = hashlib.sha1(f"{repo_id}:{node_type}:{key}".encode("utf-8")).hexdigest()[:16]
    return f"{node_type}_{digest}"


def stable_edge_id(repo_id: str, source_id: str, target_id: str, rel_type: str) -> str:
    digest = hashlib.sha1(f"{repo_id}:{source_id}:{rel_type}:{target_id}".encode("utf-8")).hexdigest()[:16]
    return f"edge_{digest}"


@dataclass(slots=True)
class GraphNodeData:
    id: str
    node_type: str  # repository | directory | file | class | function | method | external
    label: str
    path: str | None = None
    qualified_name: str | None = None
    language: str | None = None
    file_type: str | None = None
    line_count: int | None = None
    start_line: int | None = None
    end_line: int | None = None
    parent_id: str | None = None
    file_id: str | None = None
    is_entry_point: bool = False
    entry_point_reason: str | None = None
    parse_error: str | None = None
    docstring_summary: str | None = None
    in_degree: int = 0
    out_degree: int = 0
    symbol_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "node_type": self.node_type,
            "label": self.label,
            "path": self.path,
            "qualified_name": self.qualified_name,
            "language": self.language,
            "file_type": self.file_type,
            "line_count": self.line_count,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "parent_id": self.parent_id,
            "file_id": self.file_id,
            "is_entry_point": self.is_entry_point,
            "entry_point_reason": self.entry_point_reason,
            "parse_error": self.parse_error,
            "docstring_summary": self.docstring_summary,
            "in_degree": self.in_degree,
            "out_degree": self.out_degree,
            "symbol_count": self.symbol_count,
            "metadata": self.metadata,
        }


@dataclass(slots=True)
class GraphEdgeData:
    id: str
    source: str
    target: str
    relationship_type: str  # contains | imports | defines | calls | inherits
    resolution_status: str = "resolved"  # resolved | resolved_internal | external | stdlib | unresolved
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "target": self.target,
            "relationship_type": self.relationship_type,
            "resolution_status": self.resolution_status,
            "metadata": self.metadata,
        }


@dataclass(slots=True)
class RepositoryGraph:
    repo_id: str
    nodes: dict[str, GraphNodeData]
    edges: dict[str, GraphEdgeData]
    unresolved_imports: list[dict[str, Any]]
    file_path_to_id: dict[str, str]
    nx_file_imports: nx.DiGraph  # directed graph of internal file -> imported file
    nx_full: nx.MultiDiGraph

    def to_snapshot_dict(self) -> dict[str, Any]:
        return {
            "nodes": [n.to_dict() for n in self.nodes.values()],
            "edges": [e.to_dict() for e in self.edges.values()],
            "unresolved_imports": self.unresolved_imports,
        }


def build_repository_graph(
    repo_id: str,
    repo_name: str,
    discovered_files: list[DiscoveredFile],
    directories: list[str],
    parsed_files: dict[str, ParsedFileResult],
    resolution: ResolutionResult,
) -> RepositoryGraph:
    nodes: dict[str, GraphNodeData] = {}
    edges: dict[str, GraphEdgeData] = {}
    file_path_to_id: dict[str, str] = {}
    dir_path_to_id: dict[str, str] = {}
    sym_lookup: dict[tuple[str, str], str] = {}  # (file_path, qualified_name) -> node_id

    def add_edge(
        source_id: str,
        target_id: str,
        rel_type: str,
        resolution_status: str = "resolved",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if source_id not in nodes or target_id not in nodes:
            return
        eid = stable_edge_id(repo_id, source_id, target_id, rel_type)
        if eid not in edges:
            edges[eid] = GraphEdgeData(
                id=eid,
                source=source_id,
                target=target_id,
                relationship_type=rel_type,
                resolution_status=resolution_status,
                metadata=metadata or {},
            )
        elif metadata and "lines" in metadata:
            existing_lines = edges[eid].metadata.setdefault("lines", [])
            for ln in metadata["lines"]:
                if ln not in existing_lines:
                    existing_lines.append(ln)

    # Repository root node
    root_id = stable_node_id(repo_id, "repository", repo_name)
    nodes[root_id] = GraphNodeData(
        id=root_id,
        node_type="repository",
        label=repo_name,
        path=".",
    )

    # Directory nodes + contains edges
    for dir_path in sorted(directories):
        did = stable_node_id(repo_id, "directory", dir_path)
        parent_posix = Path(dir_path).parent.as_posix()
        parent_id = root_id if parent_posix in ("", ".") else dir_path_to_id.get(parent_posix, root_id)
        dir_path_to_id[dir_path] = did
        nodes[did] = GraphNodeData(
            id=did,
            node_type="directory",
            label=Path(dir_path).name,
            path=dir_path,
            parent_id=parent_id,
        )
        add_edge(parent_id, did, "contains")

    # File nodes + contains edges
    for df in discovered_files:
        fid = stable_node_id(repo_id, "file", df.path)
        file_path_to_id[df.path] = fid
        parent_posix = Path(df.path).parent.as_posix()
        parent_id = root_id if parent_posix in ("", ".") else dir_path_to_id.get(parent_posix, root_id)
        parsed = parsed_files.get(df.path)
        nodes[fid] = GraphNodeData(
            id=fid,
            node_type="file",
            label=Path(df.path).name,
            path=df.path,
            language=df.language,
            file_type=df.file_type,
            line_count=df.line_count,
            parent_id=parent_id,
            file_id=fid,
            is_entry_point=bool(parsed and parsed.is_entry_point),
            entry_point_reason=parsed.entry_point_reason if parsed else None,
            parse_error=parsed.parse_error if parsed else None,
            symbol_count=len(parsed.symbols) if parsed else 0,
            metadata={
                "size_bytes": df.size_bytes,
                "content_hash": df.content_hash,
            },
        )
        add_edge(parent_id, fid, "contains")

    # Symbol nodes (classes, functions, methods) + defines/contains edges
    for file_path, parsed in parsed_files.items():
        fid = file_path_to_id.get(file_path)
        if not fid:
            continue
        for sym in parsed.symbols:
            sid = stable_node_id(repo_id, sym.kind, f"{file_path}::{sym.qualified_name}")
            sym_lookup[(file_path, sym.qualified_name)] = sid
            parent_id = fid
            if sym.parent_qualified_name:
                parent_id = sym_lookup.get((file_path, sym.parent_qualified_name), fid)

            nodes[sid] = GraphNodeData(
                id=sid,
                node_type=sym.kind,
                label=sym.name,
                path=file_path,
                qualified_name=sym.qualified_name,
                language=parsed.language,
                start_line=sym.start_line,
                end_line=sym.end_line,
                parent_id=parent_id,
                file_id=fid,
                docstring_summary=sym.docstring_summary,
                metadata={
                    "is_async": sym.is_async,
                    "bases": sym.bases,
                },
            )
            if sym.parent_qualified_name and parent_id != fid:
                add_edge(parent_id, sid, "contains")
            else:
                add_edge(fid, sid, "defines")

    # External package nodes (only third-party external packages; stdlib tracked separately in insights/metadata)
    ext_to_id: dict[str, str] = {}
    for pkg in resolution.external_packages:
        eid = stable_node_id(repo_id, "external", pkg)
        ext_to_id[pkg] = eid
        nodes[eid] = GraphNodeData(
            id=eid,
            node_type="external",
            label=pkg,
            metadata={"package_kind": "external"},
        )

    # Import edges & unresolved import records
    unresolved_imports: list[dict[str, Any]] = []
    for r_imp in resolution.imports:
        src_id = file_path_to_id.get(r_imp.source_file)
        if not src_id:
            continue
        if r_imp.resolution_status == "resolved_internal" and r_imp.target_file:
            tgt_id = file_path_to_id.get(r_imp.target_file)
            if tgt_id and tgt_id != src_id:
                add_edge(
                    src_id,
                    tgt_id,
                    "imports",
                    resolution_status="resolved_internal",
                    metadata={
                        "lines": [r_imp.line],
                        "module": r_imp.imported_module,
                    },
                )
        elif r_imp.resolution_status == "external" and r_imp.external_package:
            tgt_id = ext_to_id.get(r_imp.external_package)
            if tgt_id:
                add_edge(
                    src_id,
                    tgt_id,
                    "imports",
                    resolution_status="external",
                    metadata={
                        "lines": [r_imp.line],
                        "module": r_imp.imported_module,
                    },
                )
        elif r_imp.resolution_status == "unresolved":
            unresolved_imports.append(
                {
                    "source_file": r_imp.source_file,
                    "source_node_id": src_id,
                    "module": r_imp.imported_module,
                    "imported_names": r_imp.imported_names,
                    "line": r_imp.line,
                    "raw_statement": r_imp.raw_statement,
                    "reason": r_imp.reason or "Could not resolve module inside repository",
                }
            )

    # Inheritance edges
    for inh in resolution.inheritances:
        child_id = sym_lookup.get((inh.source_file, inh.child_qualified_name))
        if not child_id:
            continue
        if inh.resolution_status == "resolved" and inh.parent_file and inh.parent_qualified_name:
            parent_id = sym_lookup.get((inh.parent_file, inh.parent_qualified_name))
            if parent_id:
                add_edge(child_id, parent_id, "inherits", resolution_status="resolved")

    # Conservative call edges
    for call in resolution.calls:
        caller_id = sym_lookup.get((call.source_file, call.caller_qualified_name))
        callee_id = sym_lookup.get((call.callee_file, call.callee_qualified_name))
        if caller_id and callee_id and caller_id != callee_id:
            add_edge(
                caller_id,
                callee_id,
                "calls",
                resolution_status="resolved",
                metadata={"lines": [call.line], "confidence": "static_direct"},
            )

    # Build NetworkX graphs for degree computation, SCC, and impact traversals
    nx_file_imports = nx.DiGraph()
    for df in discovered_files:
        fid = file_path_to_id[df.path]
        nx_file_imports.add_node(fid, path=df.path, language=df.language)

    nx_full = nx.MultiDiGraph()
    for nid, ndata in nodes.items():
        nx_full.add_node(nid, node_type=ndata.node_type)

    # Compute file/external import degrees and symbol relation degrees
    for edata in edges.values():
        nx_full.add_edge(edata.source, edata.target, key=edata.id, relationship_type=edata.relationship_type)
        if edata.relationship_type == "imports":
            if edata.resolution_status == "resolved_internal":
                nx_file_imports.add_edge(edata.source, edata.target)
            nodes[edata.source].out_degree += 1
            nodes[edata.target].in_degree += 1
        elif edata.relationship_type in ("calls", "inherits"):
            nodes[edata.source].out_degree += 1
            nodes[edata.target].in_degree += 1

    return RepositoryGraph(
        repo_id=repo_id,
        nodes=nodes,
        edges=edges,
        unresolved_imports=unresolved_imports,
        file_path_to_id=file_path_to_id,
        nx_file_imports=nx_file_imports,
        nx_full=nx_full,
    )


def query_graph_view(
    snapshot: dict[str, Any],
    *,
    view: str = "file",
    node_id: str | None = None,
    include_external: bool = True,
    edge_types: set[str] | None = None,
    node_types: set[str] | None = None,
    directory: str | None = None,
    depth: int = 1,
    include_symbols_for: set[str] | None = None,
) -> dict[str, Any]:
    """Filter a stored graph snapshot into one of the supported views without re-parsing."""
    all_nodes: dict[str, dict[str, Any]] = {n["id"]: n for n in snapshot.get("nodes", [])}
    all_edges: list[dict[str, Any]] = snapshot.get("edges", [])

    selected_node_ids: set[str] = set()
    allowed_edge_types: set[str]

    if view == "file":
        allowed_edge_types = {"imports"}
        for nid, n in all_nodes.items():
            if n["node_type"] == "file":
                selected_node_ids.add(nid)
            elif n["node_type"] == "external" and include_external:
                selected_node_ids.add(nid)
        if include_symbols_for:
            for nid, n in all_nodes.items():
                if n["node_type"] in ("class", "function", "method") and n.get("file_id") in include_symbols_for:
                    selected_node_ids.add(nid)
            allowed_edge_types.update({"defines", "contains", "calls", "inherits"})

    elif view == "symbol":
        allowed_edge_types = {"calls", "inherits", "contains", "defines"}
        for nid, n in all_nodes.items():
            if n["node_type"] in ("class", "function", "method"):
                selected_node_ids.add(nid)
            elif n["node_type"] == "file" and n.get("symbol_count", 0) > 0:
                if node_id:
                    target = all_nodes.get(node_id)
                    if target and (nid == node_id or nid == target.get("file_id")):
                        selected_node_ids.add(nid)
        if node_id and node_id in all_nodes:
            target = all_nodes[node_id]
            if target["node_type"] == "file":
                # Focus symbols defined in that file plus their direct calls/inheritance
                file_syms = {
                    nid for nid, n in all_nodes.items()
                    if n["node_type"] in ("class", "function", "method") and n.get("file_id") == node_id
                }
                extra: set[str] = set()
                for e in all_edges:
                    if e["relationship_type"] in ("calls", "inherits"):
                        if e["source"] in file_syms:
                            extra.add(e["target"])
                        if e["target"] in file_syms:
                            extra.add(e["source"])
                selected_node_ids = file_syms | extra | {node_id}

    elif view == "directory":
        allowed_edge_types = {"contains"}
        for nid, n in all_nodes.items():
            if n["node_type"] in ("repository", "directory", "file"):
                selected_node_ids.add(nid)

    elif view == "impact":
        allowed_edge_types = {"imports", "calls", "inherits"}
        if node_id and node_id in all_nodes:
            # Build undirected/directed BFS up to `depth`
            adj_in: dict[str, set[str]] = {}
            adj_out: dict[str, set[str]] = {}
            for e in all_edges:
                if e["relationship_type"] in allowed_edge_types:
                    adj_out.setdefault(e["source"], set()).add(e["target"])
                    adj_in.setdefault(e["target"], set()).add(e["source"])

            selected_node_ids.add(node_id)
            frontier_in = {node_id}
            frontier_out = {node_id}
            for _ in range(max(1, min(depth, 5))):
                next_in: set[str] = set()
                for cur in frontier_in:
                    for nb in adj_in.get(cur, ()):
                        if nb not in selected_node_ids:
                            selected_node_ids.add(nb)
                            next_in.add(nb)
                next_out: set[str] = set()
                for cur in frontier_out:
                    for nb in adj_out.get(cur, ()):
                        if nb not in selected_node_ids:
                            if not include_external and all_nodes.get(nb, {}).get("node_type") == "external":
                                continue
                            selected_node_ids.add(nb)
                            next_out.add(nb)
                frontier_in = next_in
                frontier_out = next_out
        else:
            # Fallback to file view when no node selected
            for nid, n in all_nodes.items():
                if n["node_type"] == "file":
                    selected_node_ids.add(nid)
    else:
        raise ValueError(f"Unsupported graph view '{view}'.")

    # Apply directory prefix filter
    total_before_filters = len(selected_node_ids)
    dir_prefix = directory.strip().strip("/") if directory else None
    if dir_prefix:
        selected_node_ids = {
            nid for nid in selected_node_ids
            if all_nodes[nid]["node_type"] == "repository"
            or (all_nodes[nid].get("path") or "").startswith(dir_prefix)
            or (
                all_nodes[nid]["node_type"] == "external"
                and any(
                    e["source"] in selected_node_ids
                    and (all_nodes[e["source"]].get("path") or "").startswith(dir_prefix)
                    and e["target"] == nid
                    and e["relationship_type"] == "imports"
                    for e in all_edges
                )
            )
        }

    if not include_external:
        selected_node_ids = {
            nid for nid in selected_node_ids if all_nodes[nid]["node_type"] != "external"
        }

    if node_types:
        selected_node_ids = {
            nid for nid in selected_node_ids if all_nodes[nid]["node_type"] in node_types
        }

    effective_edge_types = (allowed_edge_types & edge_types) if edge_types else allowed_edge_types

    visible_edges = [
        e for e in all_edges
        if e["relationship_type"] in effective_edge_types
        and e["source"] in selected_node_ids
        and e["target"] in selected_node_ids
    ]

    # Prune orphan external nodes in filtered file view
    if view == "file" and include_external:
        connected_ext = {
            e["target"] for e in visible_edges
            if all_nodes.get(e["target"], {}).get("node_type") == "external"
        }
        selected_node_ids = {
            nid for nid in selected_node_ids
            if all_nodes[nid]["node_type"] != "external" or nid in connected_ext
        }

    visible_nodes = [all_nodes[nid] for nid in sorted(selected_node_ids)]
    hidden_nodes_count = max(0, total_before_filters - len(visible_nodes))
    total_edges_in_view = sum(1 for e in all_edges if e["relationship_type"] in allowed_edge_types)
    hidden_edges_count = max(0, total_edges_in_view - len(visible_edges))

    return {
        "view": view,
        "nodes": visible_nodes,
        "edges": visible_edges,
        "meta": {
            "total_nodes": len(visible_nodes),
            "total_edges": len(visible_edges),
            "hidden_nodes_count": hidden_nodes_count,
            "hidden_edges_count": hidden_edges_count,
            "filters_active": bool(dir_prefix or not include_external or node_types or edge_types),
        },
    }
