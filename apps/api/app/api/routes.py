from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Query, Request, Response, UploadFile, status

from app.core.config import (
    MAX_ARCHIVE_BYTES,
    MAX_SOURCE_VIEW_BYTES,
    RATE_LIMIT_ANALYSE_MAX,
    RATE_LIMIT_IMPORT_MAX,
    RATE_LIMIT_WINDOW_SECONDS,
)
from app.core.rate_limit import SlidingWindowRateLimiter, client_key
from app.core.security import (
    SecurityValidationError,
    derive_repo_name_from_url,
    resolve_safe_relative_file,
    sanitize_repo_name,
    validate_git_url,
)
from app.graph.builder import query_graph_view
from app.ingestion.service import get_workspace_path, remove_workspace
from app.insights.analyzer import compute_node_impact, compute_repository_insights
from app.pipeline import run_analysis_job
from app.schemas.models import (
    AnalysisJobResponse,
    FilesResponse,
    FileTreeNode,
    GraphResponse,
    ImportCreatedResponse,
    ImportFixtureRequest,
    ImportUrlRequest,
    NodeDetailResponse,
    NodeImpactResponse,
    RepositoryResponse,
    SearchResponse,
    SourceViewResponse,
    SymbolsResponse,
)
from app.storage import db

router = APIRouter(prefix="/api", tags=["archaeologist"])

import_limiter = SlidingWindowRateLimiter(RATE_LIMIT_IMPORT_MAX, RATE_LIMIT_WINDOW_SECONDS)
analyse_limiter = SlidingWindowRateLimiter(RATE_LIMIT_ANALYSE_MAX, RATE_LIMIT_WINDOW_SECONDS)


def _require_repo(repo_id: str) -> dict[str, Any]:
    repo = db.get_repository(repo_id)
    if not repo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    return repo


def _require_snapshot(repo_id: str) -> dict[str, Any]:
    _require_repo(repo_id)
    snapshot = db.get_graph_snapshot(repo_id)
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Analysis has not completed yet for this repository.",
        )
    return snapshot


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "codebase-archaeologist-api"}


@router.post(
    "/repositories/import-url",
    response_model=ImportCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def import_repository_url(
    payload: ImportUrlRequest,
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    import_limiter.check(client_key(request, "import"))
    try:
        validated_url = validate_git_url(payload.url, resolve_dns=True)
    except SecurityValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    repo_name = sanitize_repo_name(payload.name or "", fallback=derive_repo_name_from_url(validated_url))
    repo_id = uuid.uuid4().hex[:12]
    job_id = uuid.uuid4().hex[:12]

    repo = db.create_repository(
        repo_id=repo_id,
        name=repo_name,
        source_type="git",
        source_url=validated_url,
        branch=payload.branch,
    )
    job = db.create_job(job_id=job_id, repository_id=repo_id)
    repo["latest_job_id"] = job_id

    background_tasks.add_task(
        run_analysis_job,
        job_id=job_id,
        repo_id=repo_id,
        repo_name=repo_name,
        source_type="git",
        source_url=validated_url,
        branch=payload.branch,
        refetch=True,
    )
    return {"repository": repo, "job": job}


@router.post(
    "/repositories/upload",
    response_model=ImportCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_repository_zip(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> dict[str, Any]:
    import_limiter.check(client_key(request, "import"))
    filename = file.filename or "upload.zip"
    if not filename.lower().endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .zip archives are supported.",
        )

    # Read up to limit + 1 to enforce archive size ceiling without unbounded memory use
    raw = await file.read(MAX_ARCHIVE_BYTES + 1)
    if len(raw) > MAX_ARCHIVE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"ZIP archive exceeds maximum allowed size ({MAX_ARCHIVE_BYTES // (1024 * 1024)} MB).",
        )
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded ZIP archive is empty.",
        )

    raw_name = Path(filename).stem
    repo_name = sanitize_repo_name(raw_name, fallback="uploaded-repo")
    repo_id = uuid.uuid4().hex[:12]
    job_id = uuid.uuid4().hex[:12]

    repo = db.create_repository(
        repo_id=repo_id,
        name=repo_name,
        source_type="zip",
        source_url=None,
        branch="upload",
    )
    job = db.create_job(job_id=job_id, repository_id=repo_id)
    repo["latest_job_id"] = job_id

    background_tasks.add_task(
        run_analysis_job,
        job_id=job_id,
        repo_id=repo_id,
        repo_name=repo_name,
        source_type="zip",
        zip_bytes=raw,
        refetch=True,
    )
    return {"repository": repo, "job": job}


@router.post(
    "/repositories/import-fixture",
    response_model=ImportCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def import_bundled_fixture(
    payload: ImportFixtureRequest,
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    """Load the bundled sample Python repository for immediate offline exploration."""
    import_limiter.check(client_key(request, "import"))
    repo_id = uuid.uuid4().hex[:12]
    job_id = uuid.uuid4().hex[:12]
    repo_name = payload.fixture_id

    repo = db.create_repository(
        repo_id=repo_id,
        name=repo_name,
        source_type="fixture",
        source_url=None,
        branch="fixture",
    )
    job = db.create_job(job_id=job_id, repository_id=repo_id)
    repo["latest_job_id"] = job_id

    background_tasks.add_task(
        run_analysis_job,
        job_id=job_id,
        repo_id=repo_id,
        repo_name=repo_name,
        source_type="fixture",
        fixture_id=payload.fixture_id,
        refetch=True,
    )
    return {"repository": repo, "job": job}


@router.get("/repositories", response_model=list[RepositoryResponse])
def list_all_repositories() -> list[dict[str, Any]]:
    return db.list_repositories()


@router.get("/repositories/{repo_id}", response_model=RepositoryResponse)
def get_single_repository(repo_id: str) -> dict[str, Any]:
    return _require_repo(repo_id)


@router.delete("/repositories/{repo_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_single_repository(repo_id: str) -> Response:
    deleted = db.delete_repository(repo_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    remove_workspace(repo_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/repositories/{repo_id}/analyse",
    response_model=AnalysisJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def rerun_analysis(
    repo_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    analyse_limiter.check(client_key(request, "analyse"))
    repo = _require_repo(repo_id)
    job_id = uuid.uuid4().hex[:12]
    job = db.create_job(job_id=job_id, repository_id=repo_id)

    # For git repos re-fetch to capture updates; for zip/fixture re-scan the retained workspace
    background_tasks.add_task(
        run_analysis_job,
        job_id=job_id,
        repo_id=repo_id,
        repo_name=repo["name"],
        source_type=repo["source_type"],
        source_url=repo.get("source_url"),
        branch=repo.get("branch"),
        fixture_id=repo["name"] if repo["source_type"] == "fixture" else None,
        refetch=(repo["source_type"] == "git"),
    )
    return job


@router.get("/jobs/{job_id}", response_model=AnalysisJobResponse)
def get_analysis_job(job_id: str) -> dict[str, Any]:
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis job not found.")
    return job


@router.get("/repositories/{repo_id}/graph", response_model=GraphResponse)
def get_repository_graph(
    repo_id: str,
    view: str = Query(default="file", pattern="^(file|symbol|directory|impact)$"),
    node_id: str | None = Query(default=None),
    include_external: bool = Query(default=True),
    edge_types: str | None = Query(default=None, description="Comma-separated edge types"),
    node_types: str | None = Query(default=None, description="Comma-separated node types"),
    directory: str | None = Query(default=None),
    depth: int = Query(default=1, ge=1, le=5),
    expand_files: str | None = Query(default=None, description="Comma-separated file node IDs to reveal symbols for"),
) -> dict[str, Any]:
    snapshot = _require_snapshot(repo_id)
    edge_filter = {x.strip() for x in edge_types.split(",") if x.strip()} if edge_types else None
    node_filter = {x.strip() for x in node_types.split(",") if x.strip()} if node_types else None
    expand_set = {x.strip() for x in expand_files.split(",") if x.strip()} if expand_files else None

    try:
        return query_graph_view(
            snapshot,
            view=view,
            node_id=node_id,
            include_external=include_external,
            edge_types=edge_filter,
            node_types=node_filter,
            directory=directory,
            depth=depth,
            include_symbols_for=expand_set,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/repositories/{repo_id}/files", response_model=FilesResponse)
def get_repository_files(repo_id: str) -> dict[str, Any]:
    snapshot = _require_snapshot(repo_id)
    nodes = snapshot.get("nodes", [])
    dir_nodes = {n["path"]: n for n in nodes if n["node_type"] == "directory" and n.get("path")}
    file_nodes = sorted(
        (n for n in nodes if n["node_type"] == "file" and n.get("path")),
        key=lambda x: x["path"],
    )

    dir_map: dict[str, FileTreeNode] = {}
    for dpath in sorted(dir_nodes.keys()):
        dn = dir_nodes[dpath]
        dir_map[dpath] = FileTreeNode(
            id=dn["id"],
            name=dn["label"],
            path=dpath,
            node_type="directory",
            children=[],
        )

    roots: list[FileTreeNode] = []
    for dpath in sorted(dir_map.keys()):
        parent_path = Path(dpath).parent.as_posix()
        if parent_path in ("", ".") or parent_path not in dir_map:
            roots.append(dir_map[dpath])
        else:
            dir_map[parent_path].children.append(dir_map[dpath])

    for fn in file_nodes:
        fpath = fn["path"]
        leaf = FileTreeNode(
            id=fn["id"],
            name=fn["label"],
            path=fpath,
            node_type="file",
            language=fn.get("language"),
            file_type=fn.get("file_type"),
            line_count=fn.get("line_count"),
            symbol_count=fn.get("symbol_count"),
            in_degree=fn.get("in_degree"),
            out_degree=fn.get("out_degree"),
            is_entry_point=bool(fn.get("is_entry_point")),
            parse_error=fn.get("parse_error"),
            children=[],
        )
        parent_path = Path(fpath).parent.as_posix()
        if parent_path in ("", ".") or parent_path not in dir_map:
            roots.append(leaf)
        else:
            dir_map[parent_path].children.append(leaf)

    # Sort directories first, then files alphabetically at every level
    def sort_tree(items: list[FileTreeNode]) -> None:
        items.sort(key=lambda x: (0 if x.node_type == "directory" else 1, x.name.lower()))
        for item in items:
            if item.children:
                sort_tree(item.children)

    sort_tree(roots)
    return {
        "repository_id": repo_id,
        "total_files": len(file_nodes),
        "directories": sorted(dir_nodes.keys()),
        "tree": roots,
    }


@router.get("/repositories/{repo_id}/symbols", response_model=SymbolsResponse)
def get_repository_symbols(
    repo_id: str,
    kind: str | None = Query(default=None, pattern="^(class|function|method)$"),
    q: str | None = Query(default=None),
    limit: int = Query(default=300, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    snapshot = _require_snapshot(repo_id)
    query = (q or "").strip().lower()
    items = []
    for n in snapshot.get("nodes", []):
        if n["node_type"] not in ("class", "function", "method"):
            continue
        if kind and n["node_type"] != kind:
            continue
        if query:
            hay = f"{n['label']} {n.get('qualified_name') or ''} {n.get('path') or ''}".lower()
            if query not in hay:
                continue
        items.append(
            {
                "id": n["id"],
                "name": n["label"],
                "qualified_name": n.get("qualified_name") or n["label"],
                "kind": n["node_type"],
                "path": n.get("path") or "",
                "file_id": n.get("file_id") or "",
                "start_line": int(n.get("start_line") or 1),
                "end_line": int(n.get("end_line") or 1),
                "parent_id": n.get("parent_id"),
                "is_async": bool((n.get("metadata") or {}).get("is_async")),
                "docstring_summary": n.get("docstring_summary"),
            }
        )
    items.sort(key=lambda x: (x["path"], x["start_line"], x["name"]))
    total = len(items)
    return {
        "repository_id": repo_id,
        "total": total,
        "items": items[offset : offset + limit],
    }


@router.get("/repositories/{repo_id}/search", response_model=SearchResponse)
def search_repository(
    repo_id: str,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=40, ge=1, le=200),
) -> dict[str, Any]:
    snapshot = _require_snapshot(repo_id)
    term = q.strip().lower()
    if not term:
        return {"query": q, "total": 0, "results": []}

    results = []
    for n in snapshot.get("nodes", []):
        ntype = n["node_type"]
        if ntype not in ("file", "class", "function", "method", "external", "directory"):
            continue
        label = (n.get("label") or "").lower()
        qname = (n.get("qualified_name") or "").lower()
        path = (n.get("path") or "").lower()

        score = 0
        if label == term:
            score = 100
        elif label.startswith(term):
            score = 80
        elif term in label:
            score = 60
        elif qname and term in qname:
            score = 50
        elif path and term in path:
            score = 40
        else:
            continue

        # Prefer files & symbols slightly over directories
        if ntype in ("file", "class", "function", "method"):
            score += 5

        results.append(
            {
                "id": n["id"],
                "node_type": ntype,
                "label": n["label"],
                "qualified_name": n.get("qualified_name"),
                "path": n.get("path"),
                "file_id": n.get("file_id"),
                "start_line": n.get("start_line"),
                "end_line": n.get("end_line"),
                "language": n.get("language"),
                "match_score": score,
            }
        )

    results.sort(key=lambda r: (-r["match_score"], r["label"].lower(), r["path"] or ""))
    return {"query": q, "total": len(results), "results": results[:limit]}


@router.get("/nodes/{node_id}", response_model=NodeDetailResponse)
def get_node_details(node_id: str) -> dict[str, Any]:
    repo_id = db.get_repo_id_for_node(node_id)
    if not repo_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")
    snapshot = _require_snapshot(repo_id)
    nodes_by_id = {n["id"]: n for n in snapshot.get("nodes", [])}
    node = nodes_by_id.get(node_id)
    if not node:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")

    containing_file = None
    if node.get("file_id") and node["file_id"] in nodes_by_id and node["node_type"] != "file":
        containing_file = nodes_by_id[node["file_id"]]

    breadcrumb: list[str] = []
    if node.get("path"):
        breadcrumb = [p for p in node["path"].split("/") if p and p != "."]
    if node["node_type"] in ("class", "function", "method"):
        breadcrumb.append(node["label"])

    symbols = []
    if node["node_type"] == "file":
        symbols = sorted(
            (
                n for n in nodes_by_id.values()
                if n["node_type"] in ("class", "function", "method") and n.get("file_id") == node_id
            ),
            key=lambda x: (x.get("start_line") or 0, x["label"]),
        )
    elif node["node_type"] == "class":
        symbols = sorted(
            (
                n for n in nodes_by_id.values()
                if n["node_type"] in ("method", "class", "function") and n.get("parent_id") == node_id
            ),
            key=lambda x: (x.get("start_line") or 0, x["label"]),
        )

    inbound = []
    outbound = []
    for e in snapshot.get("edges", []):
        if e["relationship_type"] == "contains" and node["node_type"] == "file":
            continue
        if e["relationship_type"] == "defines":
            continue
        if e["target"] == node_id and e["source"] in nodes_by_id:
            src = nodes_by_id[e["source"]]
            inbound.append(
                {
                    "edge_id": e["id"],
                    "relationship_type": e["relationship_type"],
                    "resolution_status": e.get("resolution_status") or "resolved",
                    "node_id": src["id"],
                    "label": src["label"],
                    "node_type": src["node_type"],
                    "path": src.get("path"),
                    "lines": (e.get("metadata") or {}).get("lines", []),
                }
            )
        if e["source"] == node_id and e["target"] in nodes_by_id:
            tgt = nodes_by_id[e["target"]]
            outbound.append(
                {
                    "edge_id": e["id"],
                    "relationship_type": e["relationship_type"],
                    "resolution_status": e.get("resolution_status") or "resolved",
                    "node_id": tgt["id"],
                    "label": tgt["label"],
                    "node_type": tgt["node_type"],
                    "path": tgt.get("path"),
                    "lines": (e.get("metadata") or {}).get("lines", []),
                }
            )

    inbound.sort(key=lambda x: (x["relationship_type"], x["path"] or x["label"]))
    outbound.sort(key=lambda x: (x["relationship_type"], x["path"] or x["label"]))

    unresolved = [
        u for u in snapshot.get("unresolved_imports", [])
        if u.get("source_node_id") == node_id or u.get("source_node_id") == node.get("file_id")
    ]

    return {
        "node": node,
        "containing_file": containing_file,
        "breadcrumb": breadcrumb,
        "symbols": symbols,
        "inbound": inbound,
        "outbound": outbound,
        "unresolved_imports": unresolved,
    }


@router.get("/nodes/{node_id}/impact", response_model=NodeImpactResponse)
def get_node_impact(node_id: str) -> dict[str, Any]:
    repo_id = db.get_repo_id_for_node(node_id)
    if not repo_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")
    snapshot = _require_snapshot(repo_id)
    try:
        return compute_node_impact(snapshot, node_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/repositories/{repo_id}/insights")
def get_repository_insights(repo_id: str) -> dict[str, Any]:
    snapshot = _require_snapshot(repo_id)
    return compute_repository_insights(snapshot)


@router.get("/repositories/{repo_id}/source", response_model=SourceViewResponse)
def get_file_source(
    repo_id: str,
    path: str = Query(..., min_length=1, max_length=512),
) -> dict[str, Any]:
    _require_repo(repo_id)
    workspace_root = get_workspace_path(repo_id)
    if not workspace_root.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository workspace files are no longer available on disk.",
        )

    try:
        file_path = resolve_safe_relative_file(workspace_root, path)
    except SecurityValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.") from exc

    raw = file_path.read_bytes()
    if b"\x00" in raw[:4096]:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Binary files cannot be displayed.")

    truncated = len(raw) > MAX_SOURCE_VIEW_BYTES
    content = raw[:MAX_SOURCE_VIEW_BYTES].decode("utf-8", errors="replace")
    ext = file_path.suffix.lower()
    lang_map = {
        ".py": "python", ".pyi": "python",
        ".c": "c", ".h": "c",
        ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp", ".hxx": "cpp",
        ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
        ".ts": "typescript", ".tsx": "typescript",
        ".java": "java", ".kt": "kotlin", ".cs": "csharp",
        ".go": "go", ".rs": "rust", ".rb": "ruby", ".php": "php",
        ".html": "html", ".css": "css", ".scss": "css",
        ".json": "json", ".toml": "toml", ".yaml": "yaml", ".yml": "yaml", ".md": "markdown",
    }
    return {
        "path": path.replace("\\", "/"),
        "language": lang_map.get(ext, "text"),
        "line_count": len(content.splitlines()) if content else 0,
        "truncated": truncated,
        "content": content,
    }
