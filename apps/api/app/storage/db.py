from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import DB_PATH, ensure_directories

_db_lock = threading.RLock()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or DB_PATH
    if db_path is None:
        ensure_directories()
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(db_path: Path | None = None) -> None:
    with _db_lock:
        conn = get_connection(db_path)
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS repositories (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_url TEXT,
                    branch TEXT,
                    commit_hash TEXT,
                    status TEXT NOT NULL,
                    primary_languages_json TEXT NOT NULL DEFAULT '[]',
                    counts_json TEXT NOT NULL DEFAULT '{}',
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    last_analysed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS analysis_jobs (
                    id TEXT PRIMARY KEY,
                    repository_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    error_message TEXT,
                    started_at TEXT,
                    completed_at TEXT,
                    FOREIGN KEY (repository_id) REFERENCES repositories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS file_nodes (
                    id TEXT PRIMARY KEY,
                    repository_id TEXT NOT NULL,
                    path TEXT NOT NULL,
                    language TEXT,
                    file_type TEXT,
                    line_count INTEGER NOT NULL DEFAULT 0,
                    content_hash TEXT,
                    FOREIGN KEY (repository_id) REFERENCES repositories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS symbols (
                    id TEXT PRIMARY KEY,
                    repository_id TEXT NOT NULL,
                    file_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    qualified_name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    start_line INTEGER NOT NULL,
                    end_line INTEGER NOT NULL,
                    parent_symbol_id TEXT,
                    FOREIGN KEY (repository_id) REFERENCES repositories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS edges (
                    id TEXT PRIMARY KEY,
                    repository_id TEXT NOT NULL,
                    source_node_id TEXT NOT NULL,
                    target_node_id TEXT NOT NULL,
                    relationship_type TEXT NOT NULL,
                    resolution_status TEXT NOT NULL,
                    FOREIGN KEY (repository_id) REFERENCES repositories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS graph_snapshots (
                    repository_id TEXT PRIMARY KEY,
                    snapshot_json TEXT NOT NULL,
                    node_index_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (repository_id) REFERENCES repositories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS node_lookup (
                    node_id TEXT PRIMARY KEY,
                    repository_id TEXT NOT NULL,
                    FOREIGN KEY (repository_id) REFERENCES repositories(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_repo ON analysis_jobs(repository_id);
                CREATE INDEX IF NOT EXISTS idx_files_repo ON file_nodes(repository_id);
                CREATE INDEX IF NOT EXISTS idx_symbols_repo ON symbols(repository_id);
                CREATE INDEX IF NOT EXISTS idx_edges_repo ON edges(repository_id);
                CREATE INDEX IF NOT EXISTS idx_node_lookup_repo ON node_lookup(repository_id);
                """
            )
            conn.commit()
        finally:
            conn.close()


def _row_to_repo(row: sqlite3.Row, latest_job_id: str | None = None) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "source_type": row["source_type"],
        "source_url": row["source_url"],
        "branch": row["branch"],
        "commit_hash": row["commit_hash"],
        "status": row["status"],
        "primary_languages": json.loads(row["primary_languages_json"] or "[]"),
        "counts": json.loads(row["counts_json"] or "{}"),
        "error_message": row["error_message"],
        "created_at": row["created_at"],
        "last_analysed_at": row["last_analysed_at"],
        "latest_job_id": latest_job_id,
    }


def _row_to_job(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "repository_id": row["repository_id"],
        "status": row["status"],
        "stage": row["stage"],
        "error_message": row["error_message"],
        "started_at": row["started_at"],
        "completed_at": row["completed_at"],
    }


def create_repository(
    repo_id: str,
    name: str,
    source_type: str,
    source_url: str | None = None,
    branch: str | None = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO repositories (id, name, source_type, source_url, branch, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'queued', ?)
                """,
                (repo_id, name, source_type, source_url, branch, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM repositories WHERE id = ?", (repo_id,)).fetchone()
            return _row_to_repo(row)
        finally:
            conn.close()


def update_repository(
    repo_id: str,
    *,
    branch: str | None = None,
    commit_hash: str | None = None,
    status: str | None = None,
    primary_languages: list[dict[str, Any]] | None = None,
    counts: dict[str, Any] | None = None,
    error_message: str | None = ...,
    last_analysed_at: str | None = None,
) -> None:
    fields: list[str] = []
    values: list[Any] = []
    if branch is not None:
        fields.append("branch = ?")
        values.append(branch)
    if commit_hash is not None:
        fields.append("commit_hash = ?")
        values.append(commit_hash)
    if status is not None:
        fields.append("status = ?")
        values.append(status)
    if primary_languages is not None:
        fields.append("primary_languages_json = ?")
        values.append(json.dumps(primary_languages))
    if counts is not None:
        fields.append("counts_json = ?")
        values.append(json.dumps(counts))
    if error_message is not ...:
        fields.append("error_message = ?")
        values.append(error_message)
    if last_analysed_at is not None:
        fields.append("last_analysed_at = ?")
        values.append(last_analysed_at)
    if not fields:
        return
    values.append(repo_id)
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute(f"UPDATE repositories SET {', '.join(fields)} WHERE id = ?", values)
            conn.commit()
        finally:
            conn.close()


def list_repositories() -> list[dict[str, Any]]:
    with _db_lock:
        conn = get_connection()
        try:
            rows = conn.execute("SELECT * FROM repositories ORDER BY created_at DESC").fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                jrow = conn.execute(
                    "SELECT id FROM analysis_jobs WHERE repository_id = ? ORDER BY rowid DESC LIMIT 1",
                    (row["id"],),
                ).fetchone()
                out.append(_row_to_repo(row, latest_job_id=jrow["id"] if jrow else None))
            return out
        finally:
            conn.close()


def get_repository(repo_id: str) -> dict[str, Any] | None:
    with _db_lock:
        conn = get_connection()
        try:
            row = conn.execute("SELECT * FROM repositories WHERE id = ?", (repo_id,)).fetchone()
            if not row:
                return None
            jrow = conn.execute(
                "SELECT id FROM analysis_jobs WHERE repository_id = ? ORDER BY rowid DESC LIMIT 1",
                (repo_id,),
            ).fetchone()
            return _row_to_repo(row, latest_job_id=jrow["id"] if jrow else None)
        finally:
            conn.close()


def delete_repository(repo_id: str) -> bool:
    with _db_lock:
        conn = get_connection()
        try:
            cur = conn.execute("DELETE FROM repositories WHERE id = ?", (repo_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def create_job(job_id: str, repository_id: str) -> dict[str, Any]:
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO analysis_jobs (id, repository_id, status, stage)
                VALUES (?, ?, 'queued', 'queued')
                """,
                (job_id, repository_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM analysis_jobs WHERE id = ?", (job_id,)).fetchone()
            return _row_to_job(row)
        finally:
            conn.close()


def update_job(
    job_id: str,
    *,
    status: str | None = None,
    stage: str | None = None,
    error_message: str | None = ...,
    started_at: str | None = None,
    completed_at: str | None = None,
) -> None:
    fields: list[str] = []
    values: list[Any] = []
    if status is not None:
        fields.append("status = ?")
        values.append(status)
    if stage is not None:
        fields.append("stage = ?")
        values.append(stage)
    if error_message is not ...:
        fields.append("error_message = ?")
        values.append(error_message)
    if started_at is not None:
        fields.append("started_at = ?")
        values.append(started_at)
    if completed_at is not None:
        fields.append("completed_at = ?")
        values.append(completed_at)
    if not fields:
        return
    values.append(job_id)
    with _db_lock:
        conn = get_connection()
        try:
            conn.execute(f"UPDATE analysis_jobs SET {', '.join(fields)} WHERE id = ?", values)
            conn.commit()
        finally:
            conn.close()


def get_job(job_id: str) -> dict[str, Any] | None:
    with _db_lock:
        conn = get_connection()
        try:
            row = conn.execute("SELECT * FROM analysis_jobs WHERE id = ?", (job_id,)).fetchone()
            return _row_to_job(row) if row else None
        finally:
            conn.close()


def save_analysis_snapshot(repo_id: str, snapshot: dict[str, Any]) -> None:
    """Persist normalized relational records and graph snapshot atomically."""
    now = utc_now_iso()
    nodes = snapshot.get("nodes", [])
    edges = snapshot.get("edges", [])

    with _db_lock:
        conn = get_connection()
        try:
            conn.execute("DELETE FROM file_nodes WHERE repository_id = ?", (repo_id,))
            conn.execute("DELETE FROM symbols WHERE repository_id = ?", (repo_id,))
            conn.execute("DELETE FROM edges WHERE repository_id = ?", (repo_id,))
            conn.execute("DELETE FROM node_lookup WHERE repository_id = ?", (repo_id,))

            file_rows = [
                (
                    n["id"],
                    repo_id,
                    n.get("path") or "",
                    n.get("language"),
                    n.get("file_type"),
                    int(n.get("line_count") or 0),
                    (n.get("metadata") or {}).get("content_hash"),
                )
                for n in nodes
                if n["node_type"] == "file"
            ]
            if file_rows:
                conn.executemany(
                    """
                    INSERT INTO file_nodes (id, repository_id, path, language, file_type, line_count, content_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    file_rows,
                )

            sym_rows = [
                (
                    n["id"],
                    repo_id,
                    n.get("file_id") or "",
                    n["label"],
                    n.get("qualified_name") or n["label"],
                    n["node_type"],
                    int(n.get("start_line") or 1),
                    int(n.get("end_line") or 1),
                    n.get("parent_id") if n.get("parent_id") != n.get("file_id") else None,
                )
                for n in nodes
                if n["node_type"] in ("class", "function", "method")
            ]
            if sym_rows:
                conn.executemany(
                    """
                    INSERT INTO symbols (id, repository_id, file_id, name, qualified_name, kind, start_line, end_line, parent_symbol_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    sym_rows,
                )

            edge_rows = [
                (
                    e["id"],
                    repo_id,
                    e["source"],
                    e["target"],
                    e["relationship_type"],
                    e.get("resolution_status") or "resolved",
                )
                for e in edges
            ]
            if edge_rows:
                conn.executemany(
                    """
                    INSERT INTO edges (id, repository_id, source_node_id, target_node_id, relationship_type, resolution_status)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    edge_rows,
                )

            lookup_rows = [(n["id"], repo_id) for n in nodes]
            if lookup_rows:
                conn.executemany(
                    "INSERT OR REPLACE INTO node_lookup (node_id, repository_id) VALUES (?, ?)",
                    lookup_rows,
                )

            conn.execute(
                """
                INSERT INTO graph_snapshots (repository_id, snapshot_json, node_index_json, updated_at)
                VALUES (?, ?, '{}', ?)
                ON CONFLICT(repository_id) DO UPDATE SET
                    snapshot_json = excluded.snapshot_json,
                    updated_at = excluded.updated_at
                """,
                (repo_id, json.dumps(snapshot), now),
            )
            conn.commit()
        finally:
            conn.close()


def get_graph_snapshot(repo_id: str) -> dict[str, Any] | None:
    with _db_lock:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT snapshot_json FROM graph_snapshots WHERE repository_id = ?",
                (repo_id,),
            ).fetchone()
            return json.loads(row["snapshot_json"]) if row else None
        finally:
            conn.close()


def get_repo_id_for_node(node_id: str) -> str | None:
    with _db_lock:
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT repository_id FROM node_lookup WHERE node_id = ?",
                (node_id,),
            ).fetchone()
            return row["repository_id"] if row else None
        finally:
            conn.close()
