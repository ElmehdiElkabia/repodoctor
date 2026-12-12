import json
import shutil
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from io import StringIO
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor import environment_history as history
from repodoctor.cli import app
from repodoctor.local_state import state_directory
from repodoctor.snapshot_models import Platform, Snapshot, VersionObservation
from repodoctor.snapshots import encode_snapshot

GOOD = Snapshot(
    Platform("linux", "x86_64"),
    {"python": VersionObservation("available", "3.12")},
    {"python:app": VersionObservation("available", "1.0")},
    {"docker": "available"},
    {"8080": "free"},
    {"DATABASE_URL": "present"},
)
FAILED = replace(
    GOOD,
    runtimes={"python": VersionObservation("incompatible", "3.10")},
    dependencies={"python:app": VersionObservation("missing")},
    ports={"8080": "occupied"},
    environment={"DATABASE_URL": "missing"},
    services={"docker": "unavailable"},
)


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    root = tmp_path / "checkout"
    root.mkdir()
    return root


def test_persistence_coalesces_repeats_and_reuses_payloads(checkout: Path) -> None:
    assert history.timeline(checkout).entries == ()
    assert not (checkout.parent / "state").exists()
    first = history.save(checkout, GOOD, "a" * 40)
    repeat = history.save(checkout, GOOD, "a" * 40)
    same_state_new_commit = history.save(checkout, GOOD, "b" * 40)
    failed = history.save(checkout, FAILED, "b" * 40)
    returned = history.save(checkout, GOOD, "b" * 40)
    assert repeat.id == first.id
    assert repeat.captured_at == first.captured_at
    assert repeat.last_seen_at >= first.last_seen_at
    assert repeat.captures == 2
    assert first.id < same_state_new_commit.id < failed.id < returned.id

    # Open a separate connection to verify the persisted timeline and payload deduplication.
    entries = history.timeline(checkout).entries
    assert [item.checkpoint.id for item in entries] == [
        returned.id,
        failed.id,
        same_state_new_commit.id,
        first.id,
    ]
    assert entries[-1].checkpoint.captures == 2
    backwards = history.compare_checkpoints(checkout, (returned.id, failed.id))
    assert backwards.transition.candidate == "failed"
    assert backwards.to_dict()["regression"] is False
    database = state_directory(checkout, create=False) / "environment-history.sqlite3"
    db = sqlite3.connect(database)
    try:
        assert db.execute("SELECT count(*) FROM snapshots").fetchone() == (2,)
    finally:
        db.close()


def test_concurrent_first_captures_coalesce(checkout: Path) -> None:
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = [pool.submit(history.save, checkout, GOOD) for _ in range(8)]
        assert {run.result().id for run in runs} == {1}
    (entry,) = history.timeline(checkout).entries
    assert entry.checkpoint.captures == 8


def test_drift_and_compare_between_any_two_checkpoints(checkout: Path) -> None:
    first = history.save(checkout, GOOD)
    second = history.save(checkout, FAILED)
    third = history.save(checkout, replace(GOOD, services={"docker": "unknown"}))
    page = history.timeline(checkout)
    assert page.entries[0].checkpoint.health == "unverified"
    assert page.entries[1].regression
    assert page.entries[1].drift == (
        "Configuration",
        "Dependency",
        "Runtime",
        "Service",
    )
    assert not page.entries[0].regression

    previous = history.compare_checkpoints(checkout)
    assert (previous.baseline.id, previous.candidate.id) == (second.id, third.id)
    assert not previous.transition.regression

    result = history.compare_checkpoints(checkout, (first.id, second.id))
    assert result.transition.regression
    assert all(
        row.relevance == "impact" and row.action for row in result.transition.rows
    )
    reversed_result = history.compare_checkpoints(checkout, (second.id, first.id))
    assert not reversed_result.transition.regression
    assert (
        reversed_result.transition.rows[0].baseline
        == result.transition.rows[0].candidate
    )
    non_adjacent = history.compare_checkpoints(checkout, (first.id, third.id))
    assert [row.name for row in non_adjacent.transition.rows] == ["docker"]


def test_refused_compose_endpoint_flags_observed_regression(checkout: Path) -> None:
    before = replace(GOOD, services={"compose:db": "listening"})
    after = replace(GOOD, services={"compose:db": "not-listening"})
    history.save(checkout, before)
    history.save(checkout, after)
    comparison = history.compare_checkpoints(checkout)
    assert comparison.regression
    assert comparison.transition.drift == ("Service",)


def test_pagination_preserves_transition_across_boundary(
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(history, "PAGE_SIZE", 2)
    first = history.save(checkout, GOOD)
    second = history.save(checkout, FAILED)
    third = history.save(checkout, GOOD)
    first_page = history.timeline(checkout)
    assert [entry.checkpoint.id for entry in first_page.entries] == [
        third.id,
        second.id,
    ]
    assert first_page.entries[1].regression
    assert first_page.next_before == second.id
    second_page = history.timeline(checkout, before=first_page.next_before)
    assert [entry.checkpoint.id for entry in second_page.entries] == [first.id]
    assert second_page.next_before is None


def test_migrates_v1_preserving_checkpoint_and_rejects_future_schema(
    checkout: Path,
) -> None:
    database = state_directory(checkout, create=True) / "environment-history.sqlite3"
    db = sqlite3.connect(database)
    database.chmod(0o600)
    try:
        db.executescript("""
            CREATE TABLE snapshots (digest TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE checkpoints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                captured_at TEXT NOT NULL,
                git_commit TEXT,
                digest TEXT NOT NULL REFERENCES snapshots(digest)
            );
            CREATE INDEX checkpoint_digest ON checkpoints(digest);
            PRAGMA user_version = 1;
        """)
        payload = encode_snapshot(GOOD)
        digest = sha256(payload.encode("utf-8")).hexdigest()
        db.execute("INSERT INTO snapshots VALUES (?, ?)", (digest, payload))
        db.execute(
            "INSERT INTO checkpoints (captured_at, git_commit, digest) VALUES (?, ?, ?)",
            ("2025-01-02T03:04:05+00:00", "a" * 40, digest),
        )
        db.commit()
        page = history.timeline(checkout)
        (entry,) = page.entries
        assert entry.checkpoint.last_seen_at == entry.checkpoint.captured_at
        assert entry.checkpoint.captures == 1
        assert page.retention == history.DEFAULT_RETENTION
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert history.save(checkout, GOOD, "a" * 40).id == entry.checkpoint.id
        db.execute("PRAGMA user_version = 99")
        with pytest.raises(history.HistoryError, match="Unsupported"):
            history.timeline(checkout)
        assert db.execute("PRAGMA user_version").fetchone() == (99,)
    finally:
        db.close()


def test_retention_and_deletion_remove_unreferenced_snapshots(checkout: Path) -> None:
    first = history.save(checkout, GOOD)
    second = history.save(checkout, FAILED)
    third = history.save(checkout, GOOD)
    history.set_retention(checkout, 2)
    page = history.timeline(checkout)
    assert page.retention == 2
    assert [entry.checkpoint.id for entry in page.entries] == [third.id, second.id]
    assert history.delete(checkout, first.id) == 0
    assert history.delete(checkout, second.id) == 1
    with pytest.raises(history.HistoryError, match="no longer available"):
        history.compare_checkpoints(checkout, (second.id, third.id))
    database = state_directory(checkout, create=False) / "environment-history.sqlite3"
    db = sqlite3.connect(database)
    try:
        assert db.execute("SELECT count(*) FROM snapshots").fetchone() == (1,)
        assert history.delete(checkout, None) == 1
        assert db.execute("SELECT count(*) FROM snapshots").fetchone() == (0,)
        assert history.timeline(checkout).retention == 2
        assert history.save(checkout, FAILED).id > third.id
    finally:
        db.close()


def test_capture_uses_git_commit_and_exports_only_sanitized_data(
    checkout: Path,
) -> None:
    git = shutil.which("git")
    if not git:
        pytest.skip("Git is unavailable")
    subprocess.run([git, "init", "--quiet", "--template=", str(checkout)], check=True)
    subprocess.run(
        [
            git,
            "-C",
            str(checkout),
            "-c",
            "user.name=RepoDoctor Test",
            "-c",
            "user.email=repodoctor@example.test",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--allow-empty",
            "--quiet",
            "-m",
            "Initial checkpoint",
        ],
        check=True,
    )
    commit = subprocess.check_output(
        [git, "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    (checkout / ".env.example").write_text("DATABASE_URL=template-secret\n")
    (checkout / ".env").write_text("DATABASE_URL=live-secret\n")
    item = history.capture_checkpoint(checkout)
    assert item.git_commit == commit
    stream = StringIO()
    history.export_history(checkout, stream)
    export_data = stream.getvalue()
    assert "secret" not in export_data and str(checkout) not in export_data
    exported = json.loads(export_data)
    assert exported["history_schema_version"] == 1
    assert exported["checkpoints"][0]["snapshot"]["environment"] == {
        "DATABASE_URL": "present"
    }
    assert exported["checkpoints"][0]["git_commit"] == commit


def test_cli_records_compares_and_confirms_history_changes(
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = CliRunner()
    captures = iter((GOOD, FAILED))
    monkeypatch.setattr(history, "capture", lambda _: next(captures))
    monkeypatch.setattr(history, "_git_commit", lambda _: None)
    for _ in range(2):
        result = runner.invoke(app, ["snapshot", str(checkout)])
        assert result.exit_code == 0, result.output
    listing = runner.invoke(app, ["history", str(checkout)])
    assert listing.exit_code == 0 and "Healthy → failed" in listing.output
    diff = runner.invoke(app, ["diff", "--previous", "--path", str(checkout), "--json"])
    assert diff.exit_code == 0, diff.output
    assert json.loads(diff.output)["regression"] is True
    reverse = runner.invoke(
        app, ["diff", "--from", "2", "--to", "1", "--path", str(checkout), "--json"]
    )
    assert reverse.exit_code == 0, reverse.output
    assert json.loads(reverse.output)["baseline"]["id"] == 2
    outfile = checkout / "history.json"
    exported = runner.invoke(app, ["history", str(checkout), "--export", str(outfile)])
    assert (
        exported.exit_code == 0
        and len(json.loads(outfile.read_text())["checkpoints"]) == 2
    )
    declined = runner.invoke(app, ["history", str(checkout), "--clear"], input="n\n")
    assert declined.exit_code == 0 and len(history.timeline(checkout).entries) == 2
    deleted = runner.invoke(app, ["history", str(checkout), "--delete", "1", "--yes"])
    assert deleted.exit_code == 0 and len(history.timeline(checkout).entries) == 1
    cleared = runner.invoke(app, ["history", str(checkout), "--clear"], input="y\n")
    assert cleared.exit_code == 0 and not history.timeline(checkout).entries
