from __future__ import annotations

import io
import os
import shutil
import stat
import subprocess
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.core.config import (
    ALLOWED_FIXTURES,
    GIT_CLONE_TIMEOUT_SECONDS,
    IGNORED_DIRS,
    IGNORED_DIR_SUFFIXES,
    MAX_ARCHIVE_BYTES,
    MAX_FILE_COUNT,
    MAX_UNCOMPRESSED_BYTES,
    WORKSPACES_DIR,
    WORKSPACE_RETENTION_HOURS,
)
from app.core.security import (
    SecurityValidationError,
    is_zip_symlink,
    strip_common_root_dir,
    validate_archive_member_path,
    validate_git_url,
)


class IngestionError(RuntimeError):
    """Raised when cloning, extracting, or copying a repository fails."""


@dataclass(slots=True)
class IngestionResult:
    workspace_path: Path
    branch: str | None = None
    commit_hash: str | None = None


def _force_rmtree(path: Path, retries: int = 5, delay: float = 0.25) -> None:
    """Remove a directory tree, clearing read-only bits and retrying transient Windows locks."""
    if not path.exists():
        return

    def _on_exc(func, target, _exc):
        try:
            os.chmod(target, stat.S_IWRITE | stat.S_IREAD)
            func(target)
        except OSError:
            pass

    for attempt in range(retries):
        try:
            shutil.rmtree(path, onexc=_on_exc)
        except OSError:
            pass
        if not path.exists():
            return
        if attempt < retries - 1:
            time.sleep(delay * (attempt + 1))

    shutil.rmtree(path, ignore_errors=True)


def _finalize_cloned_workspace(staging_dir: Path, target_dir: Path) -> None:
    """Move cloned working tree into target_dir without failing on locked .git files on Windows."""
    git_meta = staging_dir / ".git"
    if git_meta.exists():
        _force_rmtree(git_meta, retries=4, delay=0.2)

    if target_dir.exists():
        _force_rmtree(target_dir)

    for attempt in range(4):
        try:
            if not git_meta.exists():
                staging_dir.rename(target_dir)
                return
            break
        except PermissionError:
            if attempt < 3:
                time.sleep(0.25 * (attempt + 1))

    # Fallback when Windows briefly holds a handle inside staging_dir/.git:
    # copy clean working-tree entries (excluding .git) into target_dir.
    target_dir.mkdir(parents=True, exist_ok=True)
    for child in staging_dir.iterdir():
        if child.name == ".git":
            continue
        dest = target_dir / child.name
        if child.is_dir():
            shutil.copytree(child, dest, symlinks=False, ignore=shutil.ignore_patterns(".git"))
        elif not child.is_symlink():
            shutil.copy2(child, dest)

    _force_rmtree(staging_dir, retries=3, delay=0.2)


def get_workspace_path(repo_id: str) -> Path:
    return WORKSPACES_DIR / repo_id


def remove_workspace(repo_id: str) -> None:
    path = get_workspace_path(repo_id)
    _force_rmtree(path)


def cleanup_expired_workspaces() -> int:
    """Remove workspace directories older than WORKSPACE_RETENTION_HOURS."""
    if not WORKSPACES_DIR.exists():
        return 0
    cutoff = time.time() - (WORKSPACE_RETENTION_HOURS * 3600)
    removed = 0
    for child in WORKSPACES_DIR.iterdir():
        if not child.is_dir():
            continue
        try:
            if child.stat().st_mtime < cutoff:
                _force_rmtree(child)
                removed += 1
        except OSError:
            continue
    return removed


def _is_ignored_dir_name(name: str) -> bool:
    return name in IGNORED_DIRS or any(name.endswith(s) for s in IGNORED_DIR_SUFFIXES)


def _check_directory_limits(root: Path) -> None:
    file_count = 0
    total_bytes = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not _is_ignored_dir_name(d)]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            if fpath.is_symlink():
                continue
            file_count += 1
            if file_count > MAX_FILE_COUNT:
                raise IngestionError(
                    f"Repository exceeds maximum file count limit ({MAX_FILE_COUNT})."
                )
            try:
                total_bytes += fpath.stat().st_size
            except OSError:
                continue
            if total_bytes > MAX_UNCOMPRESSED_BYTES:
                raise IngestionError(
                    f"Repository exceeds maximum uncompressed size limit ({MAX_UNCOMPRESSED_BYTES // (1024 * 1024)} MB)."
                )


def _run_git(args: list[str], cwd: Path | None = None, timeout: int = 15) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ASKPASS": "",
        "GIT_ALLOW_PROTOCOL": "https",
    }
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
        check=False,
    )


def clone_git_repository(repo_id: str, url: str, branch: str | None = None) -> IngestionResult:
    """Clone a public HTTPS Git repository into an isolated workspace directory."""
    validated_url = validate_git_url(url, resolve_dns=True)

    target_dir = get_workspace_path(repo_id)
    staging_dir = WORKSPACES_DIR / f"{repo_id}.tmp"
    if staging_dir.exists():
        shutil.rmtree(staging_dir, ignore_errors=True)
    WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)

    clone_args = [
        "-c", "core.hooksPath=/dev/null",
        "-c", "core.symlinks=false",
        "-c", "core.fsmonitor=false",
        "-c", "core.untrackedCache=false",
        "-c", "protocol.file.allow=never",
        "-c", "http.followRedirects=false",
        "clone",
        "--depth", "1",
        "--single-branch",
        "--no-tags",
        "--",
    ]
    if branch:
        safe_branch = branch.strip()
        if safe_branch.startswith("-") or any(c in safe_branch for c in (" ", "\t", "\n", "\r", "..")):
            raise SecurityValidationError("Invalid branch name.")
        clone_args = [
            "-c", "core.hooksPath=/dev/null",
            "-c", "core.symlinks=false",
            "-c", "core.fsmonitor=false",
            "-c", "core.untrackedCache=false",
            "-c", "protocol.file.allow=never",
            "-c", "http.followRedirects=false",
            "clone",
            "--depth", "1",
            "--single-branch",
            "--no-tags",
            "--branch", safe_branch,
            "--",
        ]

    clone_args.extend([validated_url, str(staging_dir)])

    try:
        proc = _run_git(clone_args, timeout=GIT_CLONE_TIMEOUT_SECONDS)
    except FileNotFoundError as exc:
        raise IngestionError("Git is not installed or unavailable on the server.") from exc
    except subprocess.TimeoutExpired as exc:
        _force_rmtree(staging_dir)
        raise IngestionError(
            f"Cloning repository timed out after {GIT_CLONE_TIMEOUT_SECONDS} seconds."
        ) from exc

    if proc.returncode != 0:
        _force_rmtree(staging_dir)
        # Do not expose local filesystem paths or credentials
        stderr_line = (proc.stderr or "").strip().splitlines()
        hint = stderr_line[-1] if stderr_line else "Unknown Git error"
        if "not found" in hint.lower() or "repository" in hint.lower() and "does not exist" in hint.lower():
            raise IngestionError("Repository could not be found or is not publicly accessible.")
        if "authentication" in hint.lower() or "could not read username" in hint.lower():
            raise IngestionError("Repository requires authentication. Only public repositories are supported.")
        if "remote branch" in hint.lower() and "not found" in hint.lower():
            raise IngestionError(f"Branch '{branch}' was not found in the remote repository.")
        raise IngestionError("Failed to clone repository. Verify the URL is a valid public HTTPS Git repository.")

    try:
        _check_directory_limits(staging_dir)

        detected_branch: str | None = branch
        commit_hash: str | None = None
        b_proc = _run_git(["-c", "core.fsmonitor=false", "rev-parse", "--abbrev-ref", "HEAD"], cwd=staging_dir, timeout=10)
        if b_proc.returncode == 0 and b_proc.stdout.strip() and b_proc.stdout.strip() != "HEAD":
            detected_branch = b_proc.stdout.strip()
        c_proc = _run_git(["-c", "core.fsmonitor=false", "rev-parse", "--short=12", "HEAD"], cwd=staging_dir, timeout=10)
        if c_proc.returncode == 0 and c_proc.stdout.strip():
            commit_hash = c_proc.stdout.strip()

        _finalize_cloned_workspace(staging_dir, target_dir)
    except Exception:
        _force_rmtree(staging_dir)
        raise

    return IngestionResult(workspace_path=target_dir, branch=detected_branch, commit_hash=commit_hash)


def extract_zip_archive(repo_id: str, zip_bytes: bytes) -> IngestionResult:
    """Safely extract an uploaded ZIP archive with traversal, symlink, and zip-bomb guards."""
    if not zip_bytes:
        raise IngestionError("Uploaded ZIP archive is empty.")
    if len(zip_bytes) > MAX_ARCHIVE_BYTES:
        raise IngestionError(
            f"ZIP archive exceeds maximum allowed size ({MAX_ARCHIVE_BYTES // (1024 * 1024)} MB)."
        )

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise IngestionError("Uploaded file is not a valid ZIP archive.") from exc

    target_dir = get_workspace_path(repo_id)
    staging_dir = WORKSPACES_DIR / f"{repo_id}.tmp"
    if staging_dir.exists():
        shutil.rmtree(staging_dir, ignore_errors=True)
    staging_dir.mkdir(parents=True, exist_ok=True)

    try:
        with zf:
            infos = zf.infolist()
            if not infos:
                raise IngestionError("ZIP archive contains no files.")
            if len(infos) > MAX_FILE_COUNT * 2:
                raise IngestionError(
                    f"ZIP archive contains too many entries (limit: {MAX_FILE_COUNT} files)."
                )

            # Validate every member before extracting anything
            file_infos: list[zipfile.ZipInfo] = []
            declared_total = 0
            for info in infos:
                if is_zip_symlink(info.external_attr):
                    raise SecurityValidationError(
                        f"Archive contains a symbolic link, which is not permitted: '{info.filename}'."
                    )
                validate_archive_member_path(info.filename, staging_dir)
                if not info.is_dir():
                    declared_total += info.file_size
                    if declared_total > MAX_UNCOMPRESSED_BYTES:
                        raise IngestionError(
                            f"ZIP archive uncompressed size exceeds limit ({MAX_UNCOMPRESSED_BYTES // (1024 * 1024)} MB)."
                        )
                    file_infos.append(info)

            if len(file_infos) > MAX_FILE_COUNT:
                raise IngestionError(
                    f"ZIP archive exceeds maximum file count limit ({MAX_FILE_COUNT})."
                )

            common_root = strip_common_root_dir([info.filename for info in file_infos])
            # Only strip common root if it's not a single file at root
            should_strip = common_root is not None and all(
                info.filename.replace("\\", "/").startswith(f"{common_root}/") for info in file_infos
            )

            actual_total = 0
            for info in file_infos:
                raw_name = info.filename.replace("\\", "/")
                rel_name = raw_name[len(common_root) + 1 :] if should_strip and common_root else raw_name
                if not rel_name:
                    continue
                # Skip ignored directories when extracting
                parts = rel_name.split("/")
                if any(_is_ignored_dir_name(p) for p in parts[:-1]):
                    continue

                dest_path = validate_archive_member_path(rel_name, staging_dir)
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, dest_path.open("wb") as dst:
                    while True:
                        chunk = src.read(65536)
                        if not chunk:
                            break
                        actual_total += len(chunk)
                        if actual_total > MAX_UNCOMPRESSED_BYTES:
                            raise IngestionError(
                                f"ZIP archive exceeded uncompressed size limit ({MAX_UNCOMPRESSED_BYTES // (1024 * 1024)} MB)."
                            )
                        dst.write(chunk)

        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        staging_dir.rename(target_dir)
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    return IngestionResult(workspace_path=target_dir, branch="upload", commit_hash=None)


def copy_bundled_fixture(repo_id: str, fixture_id: str) -> IngestionResult:
    """Copy a bundled read-only fixture into an isolated workspace for immediate offline demos."""
    fixture_path = ALLOWED_FIXTURES.get(fixture_id)
    if fixture_path is None or not fixture_path.is_dir():
        raise IngestionError(f"Unknown fixture identifier '{fixture_id}'.")

    target_dir = get_workspace_path(repo_id)
    if target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)
    WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fixture_path, target_dir)
    return IngestionResult(workspace_path=target_dir, branch="fixture", commit_hash=None)
