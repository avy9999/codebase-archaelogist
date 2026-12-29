from __future__ import annotations

import io
import stat
import zipfile
from pathlib import Path

import pytest

from app.core.security import SecurityValidationError, resolve_safe_relative_file, validate_git_url
from app.ingestion.service import IngestionError, extract_zip_archive


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "/etc/passwd",
        "C:\\Windows\\System32",
        "file:///tmp/repo",
        "http://github.com/owner/repo.git",
        "ssh://git@github.com/owner/repo.git",
        "git://github.com/owner/repo.git",
        "git@github.com:owner/repo.git",
        "https://user:pass@github.com/owner/repo.git",
        "https://localhost/owner/repo.git",
        "https://127.0.0.1/owner/repo.git",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.1/internal/repo.git",
        "https://192.168.1.5/internal/repo.git",
        "https://example.com:8443/owner/repo.git",
        "https://github.com/owner/repo.git?ref=main",
    ],
)
def test_rejects_unsafe_git_urls(bad_url: str) -> None:
    with pytest.raises(SecurityValidationError):
        validate_git_url(bad_url, resolve_dns=False)


def test_accepts_valid_public_https_git_url() -> None:
    url = validate_git_url("https://github.com/pallets/flask.git", resolve_dns=False)
    assert url == "https://github.com/pallets/flask.git"


def test_rejects_zip_path_traversal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ingestion.service.WORKSPACES_DIR", tmp_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../evil.py", "print('escape')")
    with pytest.raises(SecurityValidationError):
        extract_zip_archive("repo_trav", buf.getvalue())


def test_rejects_zip_symlink(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ingestion.service.WORKSPACES_DIR", tmp_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link.py")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(info, "/etc/passwd")
    with pytest.raises(SecurityValidationError):
        extract_zip_archive("repo_sym", buf.getvalue())


def test_rejects_invalid_and_empty_zip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ingestion.service.WORKSPACES_DIR", tmp_path)
    with pytest.raises(IngestionError):
        extract_zip_archive("repo_empty", b"")
    with pytest.raises(IngestionError):
        extract_zip_archive("repo_bad", b"not a zip archive")


def test_extracts_valid_zip_and_strips_common_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.ingestion.service.WORKSPACES_DIR", tmp_path)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("my-repo-main/app.py", "def run():\n    return 1\n")
        zf.writestr("my-repo-main/utils.py", "def ok():\n    return True\n")
    res = extract_zip_archive("repo_ok", buf.getvalue())
    assert (res.workspace_path / "app.py").is_file()
    assert (res.workspace_path / "utils.py").is_file()


def test_source_viewer_path_traversal_rejected(tmp_path: Path) -> None:
    (tmp_path / "safe.py").write_text("x = 1\n", encoding="utf-8")
    assert resolve_safe_relative_file(tmp_path, "safe.py").name == "safe.py"
    with pytest.raises(SecurityValidationError):
        resolve_safe_relative_file(tmp_path, "../secret.txt")
    with pytest.raises(SecurityValidationError):
        resolve_safe_relative_file(tmp_path, "/etc/passwd")


def test_force_rmtree_removes_readonly_git_files(tmp_path: Path) -> None:
    import os
    import stat
    from app.ingestion.service import _finalize_cloned_workspace

    staging = tmp_path / "repo.tmp"
    target = tmp_path / "repo"
    git_dir = staging / ".git" / "objects" / "ab"
    git_dir.mkdir(parents=True)
    ro_file = git_dir / "deadbeef"
    ro_file.write_bytes(b"obj")
    os.chmod(ro_file, stat.S_IREAD)
    (staging / "main.py").write_text("print('hi')\n", encoding="utf-8")

    _finalize_cloned_workspace(staging, target)
    assert (target / "main.py").is_file()
    assert not (target / ".git").exists()
    assert not staging.exists()
