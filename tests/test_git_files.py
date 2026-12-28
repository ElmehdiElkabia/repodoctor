import os
import shutil
import subprocess
from pathlib import Path

import pytest

from repodoctor.git_files import GitFormatError, git_directory, head_commit

GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(GIT is None, reason="Git is required to build fixtures")


def git(root: Path, *args: str) -> str:
    assert GIT is not None
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(root.parent),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }
    return subprocess.run(
        [GIT, "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    ).stdout.strip()


def repository(tmp_path: Path, *init: str) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main", *init)
    (root / "file.txt").write_text("one\n")
    git(root, "add", "file.txt")
    git(root, "commit", "-q", "-m", "one")
    return root


def test_matches_git_for_loose_packed_detached_and_worktree_heads(
    tmp_path: Path,
) -> None:
    root = repository(tmp_path)
    assert head_commit(root) == git(root, "rev-parse", "HEAD")

    git(root, "pack-refs", "--all")
    assert not (root / ".git" / "refs" / "heads" / "main").exists()
    assert head_commit(root) == git(root, "rev-parse", "HEAD")

    (root / "file.txt").write_text("two\n")
    git(root, "commit", "-q", "-am", "two")
    git(root, "checkout", "-q", "--detach", "HEAD~1")
    assert head_commit(root) == git(root, "rev-parse", "HEAD")

    worktree = tmp_path / "worktree"
    git(root, "worktree", "add", "-q", "-b", "feature", str(worktree), "main")
    assert (worktree / ".git").is_file()
    assert head_commit(worktree) == git(worktree, "rev-parse", "HEAD")
    assert head_commit(worktree) != head_commit(root)


def test_supports_sha256_repositories(tmp_path: Path) -> None:
    try:
        root = repository(tmp_path, "--object-format=sha256")
    except subprocess.CalledProcessError:
        pytest.skip("This Git does not support SHA-256 repositories")
    commit = head_commit(root)
    assert commit is not None and len(commit) == 64
    assert commit == git(root, "rev-parse", "HEAD")


def test_unborn_missing_and_unsupported_heads_return_none(tmp_path: Path) -> None:
    assert head_commit(tmp_path) is None
    unborn = tmp_path / "unborn"
    unborn.mkdir()
    git(unborn, "init", "-q", "-b", "main")
    assert head_commit(unborn) is None

    root = repository(tmp_path)
    (root / ".git" / "reftable").mkdir()
    assert head_commit(root) is None


@pytest.mark.parametrize(
    "head",
    [
        "ref: refs/heads/../../../../outside",
        "ref: refs/heads/.hidden",
        "ref: HEAD",
        "ref: refs/heads/main.lock",
        "ref: /etc/passwd",
        "not a ref",
        "",
    ],
)
def test_rejects_malformed_heads(tmp_path: Path, head: str) -> None:
    root = repository(tmp_path)
    (tmp_path / "outside").write_text(git(root, "rev-parse", "HEAD") + "\n")
    (root / ".git" / "HEAD").write_text(head + "\n")
    assert head_commit(root) is None


def test_refuses_symlinks_and_loops(tmp_path: Path) -> None:
    root = repository(tmp_path)
    commit = git(root, "rev-parse", "HEAD")
    outside = tmp_path / "outside"
    outside.write_text(commit + "\n")
    ref = root / ".git" / "refs" / "heads" / "main"
    ref.unlink()
    ref.symlink_to(outside)
    assert head_commit(root) is None

    ref.unlink()
    ref.write_text("ref: refs/heads/other\n")
    (ref.parent / "other").write_text("ref: refs/heads/main\n")
    assert head_commit(root) is None


def test_never_runs_programs_named_in_repository_config(tmp_path: Path) -> None:
    root = repository(tmp_path)
    commit = git(root, "rev-parse", "HEAD")
    marker = tmp_path / "ran"
    script = tmp_path / "hook.sh"
    script.write_text(f"#!/bin/sh\ntouch {marker}\n")
    script.chmod(0o755)
    with (root / ".git" / "config").open("a") as config:
        config.write(f"[core]\n\tfsmonitor = {script}\n\thooksPath = {tmp_path}\n")
    assert head_commit(root) == commit
    assert not marker.exists()


def test_git_directory_follows_gitdir_files(tmp_path: Path) -> None:
    root = tmp_path / "checkout"
    real = tmp_path / "real-git"
    root.mkdir()
    real.mkdir()
    (root / ".git").write_text(f"gitdir: {real}\n")
    assert git_directory(root) == real.resolve()
    (root / ".git").write_text("nonsense\n")
    with pytest.raises(GitFormatError):
        git_directory(root)
    (root / ".git").write_text(f"gitdir: {tmp_path / 'absent'}\n")
    with pytest.raises(GitFormatError):
        git_directory(root)
