"""Find committed credentials and exposed services without running project code.

Findings name the rule, file, and line only. Matched values never leave this
module, so reports stay safe to share.
"""

import os
import re
import stat
from collections.abc import Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase
from hashlib import sha1, sha256
from itertools import islice
from pathlib import Path, PurePosixPath

from ..compose import Compose
from ..graph import data_store
from ..models import Finding
from ..project import Project, read_file
from .environments import ENV_TEMPLATES
from .python import EXCLUDED_DIRECTORIES

MAX_FILES = 50_000
MAX_SCAN_BYTES = 64 * 1024 * 1024
MAX_INDEX_BYTES = 64 * 1024 * 1024
MAX_FINDINGS = 100
_MAX_PER_FILE = 5
_BINARY_PROBE = 8192


@dataclass(frozen=True)
class _Rule:
    title: str
    pattern: re.Pattern[str]


# High-confidence provider formats only. Generic entropy rules are noisy.
RULES = (
    _Rule(
        "private key",
        re.compile(
            r"-----BEGIN (?:RSA |DSA |EC |OPENSSH |PGP |ENCRYPTED )?"
            r"PRIVATE KEY(?: BLOCK)?-----"
        ),
    ),
    _Rule("AWS access key ID", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    _Rule(
        "GitHub token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{82})\b"),
    ),
    _Rule("GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20}")),
    _Rule("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    _Rule(
        "Slack webhook URL",
        re.compile(
            r"https://hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]{16,}"
        ),
    ),
    _Rule("Stripe live key", re.compile(r"\b[rs]k_live_[A-Za-z0-9]{24,}")),
    _Rule("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    _Rule("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    _Rule("PyPI token", re.compile(r"\bpypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{50,}")),
    _Rule(
        "Anthropic API key",
        re.compile(r"\bsk-ant-(?:api|admin)[0-9]{2}-[A-Za-z0-9_-]{80,}"),
    ),
    _Rule(
        "OpenAI API key",
        re.compile(
            r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{20,}T3BlbkFJ[A-Za-z0-9_-]{20,}"
        ),
    ),
)

_CREDENTIAL_STORES = {".netrc", "_netrc", ".git-credentials", ".pgpass"}
_SSH_KEYS = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
_KEY_STORES = (".p12", ".pfx", ".jks", ".keystore")
_LOOPBACK = {"localhost", "::1", "[::1]"}
_REMEDIATION = (
    "Remove the value, rotate it with the provider, and load it from the "
    "environment or a secret manager. Committed values stay in Git history "
    "until the history is rewritten."
)


class IndexFormatError(ValueError):
    """The Git index cannot be read with confidence."""


def sensitive_file(path: str) -> str | None:
    """Describe a path that conventionally holds credentials."""
    name = PurePosixPath(path).name
    if name == ".env" or (name.startswith(".env.") and name not in ENV_TEMPLATES):
        return "local environment file"
    if name in _SSH_KEYS:
        return "SSH private key"
    if name in _CREDENTIAL_STORES or path == ".aws/credentials":
        return "credential store"
    if path.endswith("/.aws/credentials"):
        return "credential store"
    if name.lower().endswith(_KEY_STORES):
        return "key store"
    return None


def _placeholder(match: str) -> bool:
    tail = match[-16:]
    return len(set(tail)) < 6 or "example" in match.lower()


def find_secrets(text: str) -> Iterator[tuple[str, int]]:
    """Yield the rule title and line of each likely credential."""
    for rule in RULES:
        for match in rule.pattern.finditer(text):
            if not _placeholder(match.group()):
                yield rule.title, text.count("\n", 0, match.start()) + 1


def _varint(data: bytes, offset: int, end: int) -> tuple[int, int]:
    if offset >= end:
        raise IndexFormatError("Truncated path prefix")
    byte = data[offset]
    offset += 1
    value = byte & 0x7F
    while byte & 0x80:
        if offset >= end or value > 1 << 32:
            raise IndexFormatError("Invalid path prefix")
        byte = data[offset]
        offset += 1
        value = ((value + 1) << 7) | (byte & 0x7F)
    return value, offset


def _parse_index(data: bytes, hash_size: int) -> list[str]:
    if len(data) < 12 + hash_size or data[:4] != b"DIRC":
        raise IndexFormatError("Not a Git index")
    version = int.from_bytes(data[4:8], "big")
    count = int.from_bytes(data[8:12], "big")
    if version not in (2, 3, 4) or count > MAX_FILES:
        raise IndexFormatError("Unsupported Git index")
    end = len(data) - hash_size
    fixed = 40 + hash_size + 2
    offset = 12
    previous = b""
    paths: list[str] = []
    for _ in range(count):
        start = offset
        if offset + fixed > end:
            raise IndexFormatError("Truncated entry")
        mode = int.from_bytes(data[offset + 24 : offset + 28], "big")
        flags = int.from_bytes(data[offset + fixed - 2 : offset + fixed], "big")
        offset += fixed
        if flags & 0x4000:
            if version < 3:
                raise IndexFormatError("Unexpected extended flags")
            offset += 2
        if version == 4:
            strip, offset = _varint(data, offset, end)
            if strip > len(previous):
                raise IndexFormatError("Invalid path prefix")
            nul = data.find(b"\0", offset, end)
            if nul < 0:
                raise IndexFormatError("Unterminated path")
            path = previous[: len(previous) - strip] + data[offset:nul]
            offset = nul + 1
        else:
            nul = data.find(b"\0", offset, end)
            if nul < 0:
                raise IndexFormatError("Unterminated path")
            path = data[offset:nul]
            offset = start + ((nul - start) // 8 + 1) * 8
            if offset > end or data[nul:offset].strip(b"\0"):
                raise IndexFormatError("Invalid entry padding")
        previous = path
        kind = mode >> 12
        if kind == 0o04:
            raise IndexFormatError("Sparse index entries")
        if kind == 0o10:
            paths.append(path.decode("utf-8", errors="surrogateescape"))
    while offset + 8 <= end:
        signature = data[offset : offset + 4]
        if signature in (b"link", b"sdir"):
            raise IndexFormatError("Split or sparse index")
        offset += 8 + int.from_bytes(data[offset + 4 : offset + 8], "big")
    if offset != end:
        raise IndexFormatError("Invalid extensions")
    return list(dict.fromkeys(paths))


def parse_index(data: bytes) -> list[str]:
    """Return regular file paths from a SHA-1 or SHA-256 Git index."""
    candidates = [
        size
        for size, digest in ((20, sha1), (32, sha256))
        if len(data) > size
        and (
            digest(data[:-size]).digest() == data[-size:]
            or not data[-size:].strip(b"\0")
        )
    ]
    for size in candidates:
        try:
            return _parse_index(data, size)
        except IndexFormatError:
            continue
    raise IndexFormatError("Unrecognized Git index checksum")


def _git_directory(root: Path) -> Path | None:
    dot_git = root / ".git"
    try:
        info = dot_git.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISDIR(info.st_mode):
        return dot_git
    # Worktrees and submodules store "gitdir: <path>" in a .git file.
    text = read_file(dot_git, limit=4096).decode("utf-8").strip()
    if not text.startswith("gitdir:"):
        raise IndexFormatError("Unrecognized .git file")
    directory = (root / text.removeprefix("gitdir:").strip()).resolve()
    if not directory.is_dir():
        raise IndexFormatError("The .git file names a missing directory")
    return directory


def tracked_files(root: Path) -> list[str] | None:
    """Return files tracked in the Git index, or None outside a Git checkout."""
    directory = _git_directory(root)
    if directory is None:
        return None
    try:
        data = read_file(directory / "index", limit=MAX_INDEX_BYTES)
    except FileNotFoundError:
        return []
    return parse_index(data)


def _safe_relative(root: Path, relative: str) -> Path | None:
    parts = relative.split("/")
    if relative.startswith("/") or any(part in ("", ".", "..") for part in parts):
        return None
    path = root.joinpath(*parts)
    # Refuse entries reached through symlinked directories.
    return path if path.parent.resolve() == path.parent else None


def _walk(root: Path) -> Iterator[str | None]:
    """Yield relative file paths, then None if the entry limit was reached."""
    directories = [root]
    remaining = MAX_FILES
    while directories:
        directory = directories.pop()
        try:
            with os.scandir(directory) as stream:
                entries = list(islice(stream, remaining + 1))
        except OSError:
            continue
        if len(entries) > remaining:
            yield None
            return
        remaining -= len(entries)
        children = []
        for entry in sorted(entries, key=lambda item: item.name):
            if entry.is_symlink():
                continue
            path = Path(entry.path)
            if entry.is_dir(follow_symlinks=False):
                if (
                    not entry.name.startswith(".")
                    and entry.name not in EXCLUDED_DIRECTORIES
                    and not (path / "pyvenv.cfg").is_file()
                ):
                    children.append(path)
            elif entry.is_file(follow_symlinks=False):
                relative = path.relative_to(root).as_posix()
                # Untracked local dotenv files hold secrets by design.
                if sensitive_file(relative) != "local environment file":
                    yield relative
        directories.extend(reversed(children))


def _excluded(path: str, patterns: tuple[str, ...]) -> bool:
    return any(
        fnmatchcase(path, pattern) or fnmatchcase(path, pattern.rstrip("/") + "/*")
        for pattern in patterns
    )


def _limited(message: str) -> Finding:
    return Finding(
        "warning",
        "security-scan-limited",
        message,
        ".",
        recommendation="Scan a smaller directory or exclude generated files with security_exclude.",
    )


def _exposed_services(compose: Compose) -> Iterator[Finding]:
    for service in compose.services:
        technology = data_store(service.image)
        if technology is None:
            continue
        for port in service.ports:
            host = port.host_ip
            if not port.publishes or (host is not None and "$" in host):
                continue
            if host is not None and (host in _LOOPBACK or host.startswith("127.")):
                continue
            published = port.published if port.published is not None else port.target
            yield Finding(
                "warning",
                "exposed-data-service",
                f"{technology} service {service.name} publishes container port "
                f"{port.target} beyond this machine",
                compose.path,
                recommendation=(
                    f'Bind it to loopback, for example "127.0.0.1:{published}:'
                    f'{port.target}", unless other machines need access.'
                ),
            )
            break


def check_security(project: Project, compose: Compose | None) -> Iterator[Finding]:
    root = project.root
    exclude = project.security_exclude
    reported = 0
    try:
        tracked = tracked_files(root)
    except (OSError, UnicodeError, IndexFormatError):
        tracked = None
        yield Finding(
            "warning",
            "git-index-unverified",
            "Could not read the Git index, so tracked files were not identified",
            ".git",
            recommendation="Run git status to check the repository. RepoDoctor scanned the working tree instead.",
        )

    flagged: set[str] = set()
    if tracked is not None:
        for relative in tracked:
            description = sensitive_file(relative)
            if description is None or _excluded(relative, exclude):
                continue
            flagged.add(relative)
            reported += 1
            yield Finding(
                "error",
                "tracked-secret-file",
                f"A {description} is tracked by Git",
                relative,
                recommendation=(
                    "Stop tracking it with git rm --cached, add it to .gitignore, "
                    "and rotate any credentials it contained. Committed values stay "
                    "in Git history until the history is rewritten."
                ),
            )

    candidates: Iterator[str | None] = (
        iter(tracked) if tracked is not None else _walk(root)
    )
    scanned_bytes = 0
    for candidate in candidates:
        if candidate is None:
            yield _limited("Security scan reached its file limit")
            break
        relative = candidate
        if relative in flagged or _excluded(relative, exclude):
            continue
        path = _safe_relative(root, relative)
        if path is None:
            continue
        try:
            data = read_file(path)
        except OSError:
            # Missing (sparse or deleted), oversized, or non-regular entries.
            continue
        if b"\0" in data[:_BINARY_PROBE]:
            continue
        scanned_bytes += len(data)
        if scanned_bytes > MAX_SCAN_BYTES:
            yield _limited("Security scan reached its size limit")
            break
        text = data.decode("utf-8", errors="replace")
        seen = set()
        for title, line in find_secrets(text):
            if (title, line) in seen:
                continue
            seen.add((title, line))
            if len(seen) > _MAX_PER_FILE:
                break
            if reported >= MAX_FINDINGS:
                yield _limited("Security scan reached its finding limit")
                return
            reported += 1
            yield Finding(
                "error",
                "exposed-secret",
                f"Possible {title} in this file",
                relative,
                line,
                _REMEDIATION,
            )

    if compose is not None and not _excluded(compose.path, exclude):
        yield from _exposed_services(compose)
