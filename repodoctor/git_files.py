"""Read Git metadata files directly instead of running Git.

Repository configuration can make some Git commands run programs, so
RepoDoctor reads the few files it needs itself. Reads are bounded, refuse
symlinked files, and accept only well-formed reference names.
"""

import re
import stat
from pathlib import Path

from .project import read_file

MAX_REF_BYTES = 4096
MAX_PACKED_REFS_BYTES = 16 * 1024 * 1024
_MAX_SYMBOLIC_HOPS = 5
_OBJECT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_REF_PART = re.compile(r"[^\x00-\x20\x7f~^:?*\[\\]+")


class GitFormatError(ValueError):
    """Git metadata is present but cannot be read safely."""


def git_directory(root: Path) -> Path | None:
    """Return the checkout's Git directory, or None outside a Git checkout."""
    dot_git = root / ".git"
    try:
        info = dot_git.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISDIR(info.st_mode):
        return dot_git
    # Worktrees and submodules store "gitdir: <path>" in a .git file.
    text = read_file(dot_git, limit=MAX_REF_BYTES).decode("utf-8").strip()
    if not text.startswith("gitdir:"):
        raise GitFormatError("Unrecognized .git file")
    directory = (root / text.removeprefix("gitdir:").strip()).resolve()
    if not directory.is_dir():
        raise GitFormatError("The .git file names a missing directory")
    return directory


def _common_directory(directory: Path) -> Path:
    # Linked worktrees keep shared references in the directory "commondir" names.
    try:
        text = read_file(directory / "commondir", limit=MAX_REF_BYTES).decode("utf-8")
    except FileNotFoundError:
        return directory
    common = (directory / text.strip()).resolve()
    if not common.is_dir():
        raise GitFormatError("The commondir file names a missing directory")
    return common


def _valid_ref(name: str) -> bool:
    parts = name.split("/")
    return (
        name.startswith("refs/")
        and not name.endswith((".lock", "."))
        and ".." not in name
        and "@{" not in name
        and all(
            _REF_PART.fullmatch(part) and not part.startswith(".") for part in parts
        )
    )


def _read_ref(directory: Path, name: str) -> str | None:
    try:
        return read_file(
            directory.joinpath(*name.split("/")), limit=MAX_REF_BYTES
        ).decode("utf-8")
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return None


def _packed_ref(common: Path, name: str) -> str | None:
    try:
        data = read_file(common / "packed-refs", limit=MAX_PACKED_REFS_BYTES)
    except FileNotFoundError:
        return None
    for line in data.decode("utf-8").splitlines():
        if line.startswith(("#", "^")):
            continue
        value, _, ref = line.partition(" ")
        if ref == name:
            return value
    return None


def head_commit(root: Path) -> str | None:
    """Return the commit HEAD names, or None if it cannot be determined.

    Supports loose and packed references, detached HEAD, and linked
    worktrees. Repositories using the reftable format, unborn branches, and
    malformed metadata return None. The commit object itself is not opened.
    """
    try:
        directory = git_directory(root)
        if directory is None:
            return None
        common = _common_directory(directory)
        if (common / "reftable").exists():
            return None
        text = _read_ref(directory, "HEAD")
        for _ in range(_MAX_SYMBOLIC_HOPS):
            if text is None:
                return None
            value = text.strip()
            if _OBJECT_ID.fullmatch(value):
                return value
            if not value.startswith("ref: "):
                return None
            name = value.removeprefix("ref: ").strip()
            if not _valid_ref(name):
                return None
            # Per-worktree references live beside HEAD; shared ones in common.
            text = (
                _read_ref(directory, name)
                or _read_ref(common, name)
                or _packed_ref(common, name)
            )
    except (OSError, UnicodeError, GitFormatError):
        return None
    return None
