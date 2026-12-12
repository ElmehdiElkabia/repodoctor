"""Persist validated snapshots and their observation windows in SQLite."""

import json
import os
import re
import sqlite3
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import TextIO

from .checks.tools import executable, probe
from .history_analysis import Health, Transition, analyze_transition, health
from .local_state import state_directory
from .project import validate_root
from .snapshot_models import Snapshot, parse_snapshot
from .snapshots import capture, encode_snapshot

DEFAULT_RETENTION = 100
MAX_RETENTION = 1000
PAGE_SIZE = 25
MAX_ID = 2**63 - 1
_SCHEMA_VERSION = 2
_COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
_SELECT = """
SELECT c.id, c.captured_at, c.last_seen_at, c.git_commit, c.captures, s.payload
FROM checkpoints AS c JOIN snapshots AS s USING (digest)
"""


class HistoryError(RuntimeError):
    """Environment history cannot complete the requested operation."""


@dataclass(frozen=True)
class Checkpoint:
    id: int
    captured_at: str
    last_seen_at: str
    git_commit: str | None
    captures: int
    health: Health


@dataclass(frozen=True)
class TimelineEntry:
    checkpoint: Checkpoint
    previous_health: Health | None
    regression: bool
    drift: tuple[str, ...]


@dataclass(frozen=True)
class Timeline:
    entries: tuple[TimelineEntry, ...]
    next_before: int | None
    retention: int


@dataclass(frozen=True)
class HistoryComparison:
    baseline: Checkpoint
    candidate: Checkpoint
    transition: Transition

    @property
    def regression(self) -> bool:
        return self.baseline.id < self.candidate.id and self.transition.regression

    def to_dict(self) -> dict[str, object]:
        return {**asdict(self), "regression": self.regression}


def _migrate(db: sqlite3.Connection) -> None:
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == _SCHEMA_VERSION:
        return
    with db:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1, _SCHEMA_VERSION):
            raise HistoryError("Unsupported environment history database version.")
        if version == 0:
            db.execute(
                "CREATE TABLE snapshots (digest TEXT PRIMARY KEY, payload TEXT NOT NULL)"
            )
            db.execute("""
                CREATE TABLE checkpoints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    captured_at TEXT NOT NULL,
                    git_commit TEXT,
                    digest TEXT NOT NULL REFERENCES snapshots(digest)
                )
            """)
            db.execute("CREATE INDEX checkpoint_digest ON checkpoints(digest)")
            version = 1
        if version == 1:
            db.execute(
                "ALTER TABLE checkpoints ADD COLUMN last_seen_at TEXT NOT NULL DEFAULT ''"
            )
            db.execute("UPDATE checkpoints SET last_seen_at = captured_at")
            db.execute(
                "ALTER TABLE checkpoints ADD COLUMN captures INTEGER NOT NULL DEFAULT 1"
            )
            db.execute("""
                CREATE TABLE history_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    retention INTEGER NOT NULL
                )
            """)
            db.execute(
                "INSERT INTO history_settings VALUES (1, ?)", (DEFAULT_RETENTION,)
            )
            db.execute("PRAGMA user_version = 2")


@contextmanager
def _database(
    root: Path, *, create: bool = False
) -> Iterator[sqlite3.Connection | None]:
    try:
        directory = state_directory(root, create=create)
        path = directory / "environment-history.sqlite3"
        if create:
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
        info = path.lstat()
    except FileNotFoundError:
        if create:
            raise
        yield None
        return
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or (os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077))
    ):
        raise HistoryError(
            "The environment history database must be a private, owned file."
        )
    # mode=rw prevents an unexpected recreation if the file disappears.
    db = sqlite3.connect(f"{path.as_uri()}?mode=rw", uri=True, timeout=5)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        _migrate(db)
        yield db
    finally:
        db.close()


def _retention(db: sqlite3.Connection) -> int:
    limit = db.execute(
        "SELECT retention FROM history_settings WHERE id = 1"
    ).fetchone()[0]
    if not isinstance(limit, int) or not 1 <= limit <= MAX_RETENTION:
        raise HistoryError("Invalid environment history retention setting.")
    return limit


def _remove_unused(db: sqlite3.Connection) -> None:
    db.execute("""
        DELETE FROM snapshots
        WHERE NOT EXISTS (SELECT 1 FROM checkpoints WHERE checkpoints.digest = snapshots.digest)
    """)


def _prune(db: sqlite3.Connection, limit: int) -> None:
    db.execute(
        """
        DELETE FROM checkpoints WHERE id IN (
            SELECT id FROM checkpoints ORDER BY id DESC LIMIT -1 OFFSET ?
        )
    """,
        (limit,),
    )
    _remove_unused(db)


def _read_checkpoint(row: sqlite3.Row) -> tuple[Checkpoint, Snapshot]:
    snapshot = parse_snapshot(row["payload"])
    commit = row["git_commit"]
    if commit is not None and (
        not isinstance(commit, str) or not _COMMIT.fullmatch(commit)
    ):
        raise HistoryError("Invalid Git commit in environment history.")
    timestamps = []
    for field in ("captured_at", "last_seen_at"):
        # Normalize persisted timestamps before returning them in an export.
        try:
            date = datetime.fromisoformat(row[field])
            if date.utcoffset() is None:
                raise ValueError
            timestamps.append(date.astimezone(UTC).isoformat())
        except (TypeError, ValueError) as error:
            raise HistoryError("Invalid timestamp in environment history.") from error
    return Checkpoint(
        row["id"],
        timestamps[0],
        timestamps[1],
        commit,
        row["captures"],
        health(snapshot),
    ), snapshot


def _git_commit(root: Path) -> str | None:
    git = executable("git", root)
    value = (
        probe(git, "-C", str(root), "rev-parse", "--verify", "HEAD^{commit}")
        if git
        else None
    )
    return value if value and _COMMIT.fullmatch(value) else None


def capture_checkpoint(root: Path) -> Checkpoint:
    root = validate_root(root)
    commit_before = _git_commit(root)
    snapshot = capture(root)
    commit_after = _git_commit(root) if commit_before else None
    commit = commit_before if commit_before == commit_after else None
    return save(root, snapshot, commit)


def save(root: Path, snapshot: Snapshot, commit: str | None = None) -> Checkpoint:
    payload = encode_snapshot(snapshot)
    if commit is not None and not _COMMIT.fullmatch(commit):
        raise HistoryError("Invalid Git commit for snapshot.")
    digest = sha256(payload.encode("utf-8")).hexdigest()
    with _database(root, create=True) as db:
        assert db is not None
        with db:
            db.execute("BEGIN IMMEDIATE")
            now = datetime.now(UTC).isoformat()
            latest = db.execute("""
                SELECT id, digest, git_commit, last_seen_at FROM checkpoints ORDER BY id DESC LIMIT 1
            """).fetchone()
            if latest and latest["digest"] == digest and latest["git_commit"] == commit:
                db.execute(
                    """
                    UPDATE checkpoints SET last_seen_at = ?, captures = captures + 1 WHERE id = ?
                """,
                    (max(now, latest["last_seen_at"]), latest["id"]),
                )
                checkpoint_id = latest["id"]
            else:
                db.execute(
                    "INSERT OR IGNORE INTO snapshots VALUES (?, ?)", (digest, payload)
                )
                checkpoint_id = db.execute(
                    """
                    INSERT INTO checkpoints (captured_at, git_commit, digest, last_seen_at)
                    VALUES (?, ?, ?, ?)
                """,
                    (now, commit, digest, now),
                ).lastrowid
            _prune(db, _retention(db))
            return _read_checkpoint(
                db.execute(_SELECT + " WHERE c.id = ?", (checkpoint_id,)).fetchone()
            )[0]


def timeline(root: Path, *, before: int | None = None) -> Timeline:
    with _database(root) as db:
        if db is None:
            return Timeline((), None, DEFAULT_RETENTION)
        db.execute("BEGIN")
        if before is None:
            rows = db.execute(_SELECT + " ORDER BY c.id DESC LIMIT ?", (PAGE_SIZE + 1,))
        else:
            rows = db.execute(
                _SELECT + " WHERE c.id < ? ORDER BY c.id DESC LIMIT ?",
                (before, PAGE_SIZE + 1),
            )
        records = [_read_checkpoint(row) for row in rows]
        entries = []
        for index, (current, snapshot) in enumerate(records[:PAGE_SIZE]):
            previous = records[index + 1][1] if index + 1 < len(records) else None
            transition = analyze_transition(previous, snapshot) if previous else None
            entries.append(
                TimelineEntry(
                    current,
                    transition.baseline if transition else None,
                    bool(transition and transition.regression),
                    transition.drift if transition else (),
                )
            )
        next_before = entries[-1].checkpoint.id if len(records) > PAGE_SIZE else None
        return Timeline(tuple(entries), next_before, _retention(db))


def compare_checkpoints(
    root: Path, ids: tuple[int, int] | None = None
) -> HistoryComparison:
    with _database(root) as db:
        if db is None:
            raise HistoryError("No environment snapshots have been recorded.")
        if ids is None:
            rows = db.execute(_SELECT + " ORDER BY c.id DESC LIMIT 2").fetchall()
            if len(rows) != 2:
                raise HistoryError(
                    "Record two checkpoints before comparing with --previous."
                )
            a, b = rows[1], rows[0]
        else:
            if ids[0] == ids[1]:
                raise HistoryError("Choose two distinct checkpoint IDs.")
            rows_by_id = {
                row["id"]: row
                for row in db.execute(_SELECT + " WHERE c.id IN (?, ?)", ids)
            }
            if len(rows_by_id) != 2:
                raise HistoryError(
                    "One or both checkpoint IDs are no longer available."
                )
            a, b = rows_by_id[ids[0]], rows_by_id[ids[1]]
        baseline, before = _read_checkpoint(a)
        candidate, after = _read_checkpoint(b)
        return HistoryComparison(baseline, candidate, analyze_transition(before, after))


def set_retention(root: Path, limit: int) -> None:
    if not 1 <= limit <= MAX_RETENTION:
        raise HistoryError(
            f"Retention must be between 1 and {MAX_RETENTION} checkpoints."
        )
    with _database(root, create=True) as db:
        assert db is not None
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE history_settings SET retention = ? WHERE id = 1", (limit,)
            )
            _prune(db, limit)


def delete(root: Path, checkpoint_id: int | None) -> int:
    with _database(root) as db:
        if db is None:
            return 0
        with db:
            db.execute("BEGIN IMMEDIATE")
            if checkpoint_id is None:
                count = db.execute("DELETE FROM checkpoints").rowcount
            else:
                count = db.execute(
                    "DELETE FROM checkpoints WHERE id = ?", (checkpoint_id,)
                ).rowcount
            _remove_unused(db)
            return count


def export_history(root: Path, stream: TextIO) -> None:
    with _database(root) as db:
        stream.write('{"history_schema_version":1,"checkpoints":[')
        if db is not None:
            for index, row in enumerate(db.execute(_SELECT + " ORDER BY c.id")):
                checkpoint, snapshot = _read_checkpoint(row)
                if index:
                    stream.write(",")
                json.dump(
                    {**asdict(checkpoint), "snapshot": snapshot.to_dict()},
                    stream,
                    separators=(",", ":"),
                )
        stream.write("]}\n")
