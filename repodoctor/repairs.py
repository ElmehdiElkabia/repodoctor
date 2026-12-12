"""Apply allowlisted repairs and keep private backups and execution history."""

import json
import os
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal
from uuid import uuid4

from .diagnostics import diagnose
from .models import Report
from .project import read_file
from .repair_plans import CONFIG_FILES, Change, PreparedEdit, prepare_edit

if os.name == "posix":
    import fcntl

_RUN_ID = re.compile(r"[0-9a-f]{32}")


class RepairError(RuntimeError):
    """A repair could not safely proceed."""


@dataclass(frozen=True)
class RepairRun:
    id: str
    timestamp: str
    operation: Literal["apply", "rollback"]
    path: str
    status: Literal["pending", "applied", "rolled-back", "failed"]
    message: str
    changes: tuple[Change, ...]
    replacement_digest: str
    backup_digest: str | None = None
    related_run: str | None = None
    errors: int | None = None
    warnings: int | None = None


def _state_path(root: Path) -> Path:
    xdg = Path(os.environ.get("XDG_STATE_HOME", ""))
    state = (xdg if xdg.is_absolute() else Path.home() / ".local" / "state").resolve()
    directory = state / "repodoctor" / sha256(os.fsencode(root)).hexdigest()
    if directory.is_relative_to(root):
        raise RepairError(
            "Private repair history must be stored outside the repository."
        )
    return directory


def _private_directory(path: Path, *, create: bool) -> None:
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise RepairError(
            "Repair state directories must be private, owned directories."
        )


@contextmanager
def _store(root: Path, *, write: bool) -> Iterator[Path]:
    if os.name != "posix":
        raise RepairError("Repair execution and history require POSIX file operations.")
    directory = _state_path(root)
    if write:
        directory.parent.parent.mkdir(parents=True, exist_ok=True)
    _private_directory(directory.parent, create=write)
    _private_directory(directory, create=write)
    if write:
        fd = os.open(directory / "lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield directory
        finally:
            os.close(fd)
    else:
        yield directory


def _read_record(path: Path) -> RepairRun:
    payload = json.loads(read_file(path))
    payload["changes"] = tuple(Change(**change) for change in payload["changes"])
    run = RepairRun(**payload)
    if run.id != path.stem:
        raise RepairError("A repair history record has an invalid run ID.")
    return run


def history(root: Path) -> tuple[RepairRun, ...]:
    if os.name != "posix":
        return ()
    try:
        with _store(root, write=False) as directory:
            runs = [
                _read_record(path)
                for path in directory.glob("*.json")
                if _RUN_ID.fullmatch(path.stem)
            ]
    except FileNotFoundError:
        return ()
    return tuple(sorted(runs, key=lambda run: (run.timestamp, run.id), reverse=True))


def _atomic_write(
    directory_fd: int,
    name: str,
    content: bytes,
    mode: int = 0o600,
    *,
    before_replace: tuple[Path, os.stat_result] | None = None,
) -> None:
    temporary = f".repodoctor-{uuid4().hex}.tmp"
    fd = os.open(
        temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory_fd
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        if before_replace:
            root, expected = before_replace
            current = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            if not os.path.samestat(root.lstat(), os.fstat(directory_fd)) or (
                current.st_dev,
                current.st_ino,
                current.st_ctime_ns,
                current.st_mtime_ns,
            ) != (
                expected.st_dev,
                expected.st_ino,
                expected.st_ctime_ns,
                expected.st_mtime_ns,
            ):
                raise RepairError("The configuration changed during the repair.")
        os.replace(temporary, name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
    except BaseException:
        try:
            os.unlink(temporary, dir_fd=directory_fd)
        except FileNotFoundError:
            pass
        raise


def _save_record(directory_fd: int, run: RepairRun) -> None:
    _atomic_write(directory_fd, f"{run.id}.json", json.dumps(asdict(run)).encode())
    os.fsync(directory_fd)


def _new_run(
    path: str,
    changes: tuple[Change, ...],
    replacement: bytes,
    *,
    related_run: str | None = None,
) -> RepairRun:
    return RepairRun(
        uuid4().hex,
        datetime.now(UTC).isoformat(),
        "rollback" if related_run else "apply",
        path,
        "pending",
        "Execution was interrupted or is still in progress.",
        changes,
        sha256(replacement).hexdigest(),
        related_run=related_run,
    )


def _update_file(
    root: Path,
    filename: str,
    original_digest: str,
    replacement: bytes,
) -> None:
    if filename not in CONFIG_FILES:
        raise RepairError("This configuration path is outside the repair allowlist.")
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.stat(filename, dir_fd=root_fd, follow_symlinks=False)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.getuid()
            or info.st_mode & 0o7000
            or not info.st_mode & stat.S_IWUSR
        ):
            raise RepairError(
                "The configuration must be an owned, writable regular file with one link."
            )
        content = read_file(Path(filename), dir_fd=root_fd)
        if sha256(content).hexdigest() != original_digest:
            raise RepairError("The configuration changed since the preview.")
        _atomic_write(
            root_fd,
            filename,
            replacement,
            stat.S_IMODE(info.st_mode),
            before_replace=(root, info),
        )
    finally:
        os.close(root_fd)


def _execute(
    root: Path,
    directory_fd: int,
    run: RepairRun,
    expected: str,
    replacement: bytes,
    *,
    backup: bytes | None = None,
) -> tuple[RepairRun, Report | None]:
    if backup is not None:
        _atomic_write(directory_fd, f"{run.id}.bak", backup)
        run = replace(run, backup_digest=sha256(backup).hexdigest())
    _save_record(directory_fd, run)
    try:
        _update_file(root, run.path, expected, replacement)
    except (OSError, RepairError) as error:
        message = (
            str(error)
            if isinstance(error, RepairError)
            else "Could not write the configuration file."
        )
        run = replace(run, status="failed", message=message)
    else:
        run = replace(
            run,
            status="rolled-back" if run.related_run else "applied",
            message="Configuration restored." if run.related_run else "Repair applied.",
        )
    _save_record(directory_fd, run)
    try:
        report = diagnose(root)
    except (OSError, RuntimeError):
        run = replace(run, message=f"{run.message} The follow-up scan failed.")
        _save_record(directory_fd, run)
        return run, None
    errors = sum(finding.severity == "error" for finding in report.findings)
    run = replace(run, errors=errors, warnings=len(report.findings) - errors)
    _save_record(directory_fd, run)
    return run, report


def apply(
    root: Path, edit: PreparedEdit, *, approved: bool
) -> tuple[RepairRun, Report | None]:
    if not approved:
        raise RepairError("Explicit approval is required.")
    root = root.resolve(strict=True)
    with _store(root, write=True) as directory:
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            report = diagnose(root)
            verified = prepare_edit(report)
            run = _new_run(edit.action.path, edit.action.changes, edit.replacement)
            if verified is None or verified != edit:
                # Log only the engine's fixed message, never unverified preview data.
                failed = replace(
                    run,
                    path=edit.action.path if edit.action.path in CONFIG_FILES else "",
                    changes=(),
                    status="failed",
                    message="The approved repair no longer matches the verified findings and file.",
                )
                _save_record(directory_fd, failed)
                return failed, report
            return _execute(
                root,
                directory_fd,
                run,
                edit.fingerprint,
                edit.replacement,
                backup=edit.original,
            )
        finally:
            os.close(directory_fd)


def rollback_preview(root: Path, run_id: str) -> RepairRun:
    if not _RUN_ID.fullmatch(run_id):
        raise RepairError("Invalid repair run ID.")
    try:
        with _store(root, write=False) as directory:
            run = _read_record(directory / f"{run_id}.json")
    except FileNotFoundError:
        raise RepairError("Repair run was not found for this repository.") from None
    if (
        run.operation != "apply"
        or run.status not in {"applied", "pending"}
        or run.path not in CONFIG_FILES
    ):
        raise RepairError("This run has no restorable repair.")
    return run


def rollback(
    root: Path, run_id: str, *, approved: bool
) -> tuple[RepairRun, Report | None]:
    if not approved:
        raise RepairError("Explicit approval is required.")
    root = root.resolve(strict=True)
    with _store(root, write=True) as directory:
        original = rollback_preview(root, run_id)
        backup = read_file(directory / f"{run_id}.bak")
        if sha256(backup).hexdigest() != original.backup_digest:
            raise RepairError("The saved backup failed its integrity check.")
        changes = tuple(
            Change(change.line, change.after, change.before)
            for change in original.changes
        )
        run = _new_run(original.path, changes, backup, related_run=run_id)
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            return _execute(
                root, directory_fd, run, original.replacement_digest, backup
            )
        finally:
            os.close(directory_fd)
