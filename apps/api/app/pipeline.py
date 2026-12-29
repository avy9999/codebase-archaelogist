"""Staged deterministic analysis pipeline."""
from __future__ import annotations

import logging
from pathlib import Path

from app.core.security import SecurityValidationError
from app.discovery.scanner import discover_files
from app.graph.builder import build_repository_graph
from app.ingestion.service import (
    IngestionError,
    clone_git_repository,
    copy_bundled_fixture,
    extract_zip_archive,
    get_workspace_path,
)
from app.insights.analyzer import compute_repository_insights
from app.parsers.registry import parse_discovered_file
from app.resolution.resolver import resolve_repository_relationships
from app.storage import db

logger = logging.getLogger("archaeologist.pipeline")


def analyze_workspace_directory(repo_id: str, repo_name: str, workspace_path: Path) -> tuple[dict, dict, list[dict]]:
    """Run deterministic discovery, Python AST parsing, resolution, and graph construction.

    Independent of FastAPI so tests and CLI callers can run it directly.
    """
    discovery = discover_files(workspace_path)
    parsed_files = {}
    for df in discovery.files:
        parsed = parse_discovered_file(workspace_path, df)
        if parsed is not None:
            parsed_files[df.path] = parsed
    resolution = resolve_repository_relationships(discovery.files, parsed_files, workspace_root=workspace_path)
    graph = build_repository_graph(
        repo_id=repo_id,
        repo_name=repo_name,
        discovered_files=discovery.files,
        directories=discovery.directories,
        parsed_files=parsed_files,
        resolution=resolution,
    )
    snapshot = graph.to_snapshot_dict()
    snapshot["directories"] = discovery.directories
    snapshot["primary_languages"] = discovery.primary_languages
    snapshot["skipped_binary_or_large"] = discovery.skipped_binary_or_large
    snapshot["stdlib_modules"] = resolution.stdlib_modules
    insights = compute_repository_insights(snapshot)
    return snapshot, insights, discovery.primary_languages


def run_analysis_job(
    *,
    job_id: str,
    repo_id: str,
    repo_name: str,
    source_type: str,
    source_url: str | None = None,
    branch: str | None = None,
    zip_bytes: bytes | None = None,
    fixture_id: str | None = None,
    refetch: bool = True,
) -> None:
    """Execute real pipeline stages sequentially and persist results."""
    now = db.utc_now_iso()
    db.update_job(job_id, status="running", stage="fetching", started_at=now, error_message=None)
    db.update_repository(repo_id, status="analysing", error_message=None)

    try:
        # Stage 1: Fetching / ingesting
        workspace_path = get_workspace_path(repo_id)
        if source_type == "git" and (refetch or not workspace_path.exists()):
            if not source_url:
                raise IngestionError("Missing Git repository URL.")
            ingested = clone_git_repository(repo_id, source_url, branch=branch)
            workspace_path = ingested.workspace_path
            db.update_repository(repo_id, branch=ingested.branch, commit_hash=ingested.commit_hash)
        elif source_type == "zip" and zip_bytes is not None:
            ingested = extract_zip_archive(repo_id, zip_bytes)
            workspace_path = ingested.workspace_path
            db.update_repository(repo_id, branch=ingested.branch)
        elif source_type == "fixture" and fixture_id is not None:
            ingested = copy_bundled_fixture(repo_id, fixture_id)
            workspace_path = ingested.workspace_path
            db.update_repository(repo_id, branch=ingested.branch)
        elif not workspace_path.exists():
            raise IngestionError("Repository workspace is no longer available. Please re-import the repository.")

        # Stage 2: Scanning files
        db.update_job(job_id, stage="scanning")
        discovery = discover_files(workspace_path)
        if not discovery.files:
            raise IngestionError("No supported text or source files were found in this repository.")

        # Stage 3: Parsing supported source files deterministically
        db.update_job(job_id, stage="parsing")
        parsed_files = {}
        for df in discovery.files:
            parsed = parse_discovered_file(workspace_path, df)
            if parsed is not None:
                parsed_files[df.path] = parsed

        # Stage 4: Resolving imports, #includes, inheritance, and conservative calls
        db.update_job(job_id, stage="resolving_imports")
        resolution = resolve_repository_relationships(discovery.files, parsed_files, workspace_root=workspace_path)

        # Stage 5: Building graph and metrics
        db.update_job(job_id, stage="building_graph")
        graph = build_repository_graph(
            repo_id=repo_id,
            repo_name=repo_name,
            discovered_files=discovery.files,
            directories=discovery.directories,
            parsed_files=parsed_files,
            resolution=resolution,
        )
        snapshot = graph.to_snapshot_dict()
        snapshot["directories"] = discovery.directories
        snapshot["primary_languages"] = discovery.primary_languages
        snapshot["skipped_binary_or_large"] = discovery.skipped_binary_or_large
        snapshot["stdlib_modules"] = resolution.stdlib_modules

        insights = compute_repository_insights(snapshot)
        summary = insights["summary"]
        counts = {
            "files": summary["total_files"],
            "python_files": summary["python_files"],
            "symbols": summary["total_symbols"],
            "relationships": summary["total_relationships"],
            "external_packages": summary["external_packages_count"],
            "circular_groups": summary["circular_groups_count"],
            "unresolved_imports": summary["unresolved_imports_count"],
            "parse_errors": summary["parse_errors_count"],
        }

        db.save_analysis_snapshot(repo_id, snapshot)
        finished_at = db.utc_now_iso()
        db.update_repository(
            repo_id,
            status="ready",
            primary_languages=discovery.primary_languages,
            counts=counts,
            error_message=None,
            last_analysed_at=finished_at,
        )
        db.update_job(job_id, status="complete", stage="complete", completed_at=finished_at, error_message=None)

    except (SecurityValidationError, IngestionError) as exc:
        msg = str(exc)
        logger.warning("Analysis job %s rejected/failed: %s", job_id, msg)
        finished_at = db.utc_now_iso()
        db.update_repository(repo_id, status="error", error_message=msg)
        db.update_job(job_id, status="failed", stage="failed", error_message=msg, completed_at=finished_at)
    except Exception:
        msg = "An unexpected error occurred while analysing the repository."
        logger.exception("Unexpected error in analysis job %s", job_id)
        finished_at = db.utc_now_iso()
        db.update_repository(repo_id, status="error", error_message=msg)
        db.update_job(job_id, status="failed", stage="failed", error_message=msg, completed_at=finished_at)
