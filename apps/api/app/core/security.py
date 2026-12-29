from __future__ import annotations

import ipaddress
import os
import re
import socket
import stat
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse


class SecurityValidationError(ValueError):
    """Raised when untrusted input violates security policy."""


# Conservative allow-list for public Git hosting URLs / general public HTTPS Git repos.
_DISALLOWED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata",
        "instance-data",
    }
)

_WINDOWS_DRIVE_RE = re.compile(r"^[a-zA-Z]:")


def _is_ip_blocked(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_git_url(raw_url: str, *, resolve_dns: bool = True) -> str:
    """Validate that a Git URL is a safe, public HTTPS URL (no SSRF / local paths)."""
    url = (raw_url or "").strip()
    if not url:
        raise SecurityValidationError("Repository URL is required.")

    if len(url) > 2048:
        raise SecurityValidationError("Repository URL is too long.")

    # Reject obvious local paths or SCP-style SSH URLs
    if url.startswith(("/", "\\", "./", "../", "~")) or _WINDOWS_DRIVE_RE.match(url):
        raise SecurityValidationError("Local filesystem paths are not allowed. Provide a public HTTPS Git URL.")

    if "@" in url.split("/", 3)[0] and "://" not in url:
        raise SecurityValidationError("SSH Git URLs are not supported. Use a public HTTPS Git URL.")

    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise SecurityValidationError(
            f"Unsupported URL scheme '{parsed.scheme or 'none'}'. Only public HTTPS Git URLs are allowed."
        )

    if parsed.username or parsed.password:
        raise SecurityValidationError("Credentials in repository URLs are not permitted. Only public repositories are supported.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise SecurityValidationError("Repository URL must include a valid hostname.")

    if hostname in _DISALLOWED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise SecurityValidationError("Access to local or internal hostnames is blocked.")

    if parsed.port not in (None, 443):
        raise SecurityValidationError("Only standard HTTPS port 443 is permitted for Git imports.")

    if not parsed.path or parsed.path == "/":
        raise SecurityValidationError("Repository URL must point to a repository path.")

    # Guard against IP literals pointing to private/loopback ranges
    is_ip_literal = False
    try:
        ipaddress.ip_address(hostname)
        is_ip_literal = True
    except ValueError:
        is_ip_literal = False

    if is_ip_literal:
        if _is_ip_blocked(hostname):
            raise SecurityValidationError("Private, loopback, link-local, or reserved IP addresses are blocked.")
    else:
        # Hostname is a domain name; resolve and verify all returned IPs
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
            except socket.gaierror as exc:
                raise SecurityValidationError(f"Could not resolve hostname '{hostname}'.") from exc

            if not infos:
                raise SecurityValidationError(f"Hostname '{hostname}' did not resolve to any IP address.")

            for info in infos:
                ip_addr = info[4][0]
                if _is_ip_blocked(ip_addr):
                    raise SecurityValidationError(
                        f"Hostname '{hostname}' resolves to a restricted network address."
                    )

    if parsed.query or parsed.fragment:
        raise SecurityValidationError("Repository URL must not include query parameters or fragments.")

    # Reject control characters or leading dash option injection
    if url.startswith("-") or any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise SecurityValidationError("Repository URL contains invalid characters.")

    return url


def derive_repo_name_from_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    name = path.rsplit("/", 1)[-1] if "/" in path else path
    if name.endswith(".git"):
        name = name[:-4]
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", name).strip("-.")
    return cleaned or "repository"


def sanitize_repo_name(name: str, fallback: str = "repository") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", (name or "").strip()).strip("-.")
    return cleaned[:100] or fallback


def validate_archive_member_path(member_name: str, destination_root: Path) -> Path:
    """Ensure a ZIP member path stays strictly inside destination_root."""
    normalized = member_name.replace("\\", "/")
    if not normalized or "\x00" in normalized:
        raise SecurityValidationError("Archive contains an invalid entry name.")

    if normalized.startswith("/") or _WINDOWS_DRIVE_RE.match(normalized):
        raise SecurityValidationError(f"Archive entry uses an absolute path: '{member_name}'.")

    pure = PurePosixPath(normalized)
    if any(part == ".." for part in pure.parts):
        raise SecurityValidationError(f"Archive entry attempts path traversal: '{member_name}'.")

    resolved_root = destination_root.resolve()
    target_path = (resolved_root / Path(*pure.parts)).resolve()

    try:
        target_path.relative_to(resolved_root)
    except ValueError as exc:
        raise SecurityValidationError(f"Archive entry escapes target directory: '{member_name}'.") from exc

    return target_path


def is_zip_symlink(external_attr: int) -> bool:
    """Return True if a ZipInfo.external_attr represents a POSIX symlink."""
    mode = (external_attr >> 16) & 0o170000
    return mode == stat.S_IFLNK


def resolve_safe_relative_file(workspace_root: Path, rel_path: str) -> Path:
    """Resolve a user-supplied relative path inside a workspace, rejecting traversal and symlinks."""
    if not rel_path or "\x00" in rel_path:
        raise SecurityValidationError("Invalid file path.")

    normalized = rel_path.replace("\\", "/").lstrip("/")
    if rel_path.startswith(("/", "\\")) or _WINDOWS_DRIVE_RE.match(rel_path):
        raise SecurityValidationError("Absolute file paths are not allowed.")

    pure = PurePosixPath(normalized)
    if any(part in ("..", "") for part in pure.parts):
        raise SecurityValidationError("Path traversal is not permitted.")

    root_resolved = workspace_root.resolve()
    candidate = root_resolved.joinpath(*pure.parts)
    if candidate.is_symlink():
        raise SecurityValidationError("Symbolic links cannot be read.")

    resolved = candidate.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise SecurityValidationError("Requested path is outside the repository workspace.") from exc

    if not resolved.is_file():
        raise FileNotFoundError("Requested file does not exist.")

    return resolved


def strip_common_root_dir(paths: list[str]) -> str | None:
    """Detect if all ZIP entries share a single top-level directory (like GitHub downloads)."""
    top_levels: set[str] = set()
    for p in paths:
        norm = p.replace("\\", "/").strip("/")
        if not norm:
            continue
        top = norm.split("/", 1)[0]
        if top:
            top_levels.add(top)
    if len(top_levels) == 1:
        return next(iter(top_levels))
    return None


def safe_to_posix_rel(path: Path, root: Path) -> str:
    """Return a workspace-relative POSIX path without ever exposing absolute host paths."""
    rel = os.path.relpath(path.resolve(), root.resolve())
    return rel.replace("\\", "/")
