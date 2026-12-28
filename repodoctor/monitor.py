"""Rescan a repository when its files change and report what changed.

Monitoring polls file metadata (name, size, modification time) without
reading contents, so it needs no platform file-watching dependency. Runtime,
service, and port changes happen outside the repository, so a periodic rescan
catches those. Optionally each changed result records an environment history
checkpoint.
"""

import os
import sqlite3
import stat
import time
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal

from . import environment_history
from .checks.python import EXCLUDED_DIRECTORIES
from .diagnostics import diagnose
from .models import Finding, Report
from .project import validate_root

MAX_ENTRIES = 50_000
_SETTLE_POLLS = 5

Trigger = Literal["start", "files", "interval"]


@dataclass(frozen=True)
class Fingerprint:
    digest: str
    limited: bool


def fingerprint(root: Path) -> Fingerprint:
    """Hash file names, sizes, and modification times under root.

    Hidden and dependency directories and symlinks are skipped, hidden files
    such as .env.example are included, and enumeration stops at MAX_ENTRIES.
    """
    digest = sha256()
    seen = 0
    directories = [root]
    while directories:
        directory = directories.pop()
        try:
            with os.scandir(directory) as iterator:
                entries = sorted(iterator, key=lambda entry: entry.name)
        except OSError:
            continue
        for entry in entries:
            seen += 1
            if seen > MAX_ENTRIES:
                return Fingerprint(digest.hexdigest(), True)
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            relative = os.path.relpath(entry.path, root)
            if stat.S_ISDIR(info.st_mode):
                if not entry.name.startswith(".") and (
                    entry.name not in EXCLUDED_DIRECTORIES
                ):
                    directories.append(Path(entry.path))
            elif stat.S_ISREG(info.st_mode):
                digest.update(
                    f"{relative}\0{info.st_size}\0{info.st_mtime_ns}\n".encode(
                        "utf-8", "surrogateescape"
                    )
                )
    return Fingerprint(digest.hexdigest(), False)


def _key(finding: Finding) -> tuple[str, str, str, str]:
    # Line numbers are left out so edits above a finding do not report it
    # as resolved and reintroduced.
    return (finding.severity, finding.code, finding.path, finding.message)


@dataclass(frozen=True)
class Event:
    kind: Literal["baseline", "changed"]
    trigger: Trigger
    time: str
    report: Report
    added: tuple[Finding, ...] = ()
    resolved: tuple[Finding, ...] = ()
    checkpoint: int | None = None
    checkpoint_error: str | None = None
    checkpoint_reused: bool = False
    watch_limited: bool = False

    @property
    def errors(self) -> int:
        return sum(finding.severity == "error" for finding in self.report.findings)

    @property
    def warnings(self) -> int:
        return len(self.report.findings) - self.errors

    @property
    def regression(self) -> bool:
        return any(finding.severity == "error" for finding in self.added)

    def to_dict(self) -> dict[str, Any]:
        return {
            "event": self.kind,
            "trigger": self.trigger,
            "time": self.time,
            "errors": self.errors,
            "warnings": self.warnings,
            "regression": self.regression,
            "added": [asdict(finding) for finding in self.added],
            "resolved": [asdict(finding) for finding in self.resolved],
            "checkpoint": self.checkpoint,
            "checkpoint_error": self.checkpoint_error,
            "checkpoint_reused": self.checkpoint_reused,
            "watch_limited": self.watch_limited,
        }


def watch(
    path: str | Path,
    *,
    interval: float = 2.0,
    rescan: float = 60.0,
    record: bool = False,
    max_scans: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> Iterator[Event]:
    """Yield a baseline event, then an event each time the findings change.

    Files are polled every ``interval`` seconds and a changed tree is scanned
    once it stops changing. A ``rescan`` above zero also scans that often
    without file changes. Scanning stops after ``max_scans`` scans if given.
    """
    root = validate_root(path)
    current = fingerprint(root)
    report = diagnose(root)
    scans = 1
    last_scan = clock()
    recorded: list[int] = []

    def event(
        kind: Literal["baseline", "changed"],
        trigger: Trigger,
        added: tuple[Finding, ...] = (),
        resolved: tuple[Finding, ...] = (),
    ) -> Event:
        checkpoint = error = None
        reused = False
        if record:
            try:
                checkpoint = environment_history.capture_checkpoint(root).id
            except (environment_history.HistoryError, OSError, sqlite3.Error):
                error = "The environment checkpoint could not be recorded."
            else:
                # History reuses the latest checkpoint when the environment
                # snapshot is unchanged, for example after a source-only edit.
                reused = checkpoint in recorded
                recorded.append(checkpoint)
        return Event(
            kind,
            trigger,
            datetime.now(UTC).isoformat(timespec="seconds"),
            report,
            added,
            resolved,
            checkpoint,
            error,
            reused,
            current.limited,
        )

    yield event("baseline", "start")
    while max_scans is None or scans < max_scans:
        sleep(interval)
        latest = fingerprint(root)
        trigger: Trigger | None = None
        if latest.digest != current.digest:
            # Wait for editors, package managers, and checkouts to finish.
            for _ in range(_SETTLE_POLLS):
                sleep(interval)
                settled = fingerprint(root)
                if settled.digest == latest.digest:
                    break
                latest = settled
            trigger = "files"
        elif rescan > 0 and clock() - last_scan >= rescan:
            trigger = "interval"
        if trigger is None:
            continue
        current = latest
        validate_root(root)
        previous = {_key(finding): finding for finding in report.findings}
        report = diagnose(root)
        scans += 1
        last_scan = clock()
        now = {_key(finding): finding for finding in report.findings}
        added = tuple(finding for key, finding in now.items() if key not in previous)
        resolved = tuple(finding for key, finding in previous.items() if key not in now)
        if added or resolved:
            yield event("changed", trigger, added, resolved)
