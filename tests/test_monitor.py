import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor import cli, environment_history, monitor
from repodoctor.cli import app
from repodoctor.monitor import Event, fingerprint, watch

Action = Callable[[], object]


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        '[project]\nname = "sample"\nversion = "1.0"\nrequires-python = ">=3.8"\n'
    )
    (project / "app.py").write_text("print('ok')\n")
    return project


def touch(path: Path, content: str) -> Action:
    def action() -> None:
        path.write_text(content)
        # Some filesystems have coarse timestamps; size changes are enough.
        os.utime(path, ns=(1, path.stat().st_mtime_ns + 10**9))

    return action


class Script:
    """Stand in for time: each sleep runs the next scripted action."""

    def __init__(self, *actions: Action | None) -> None:
        self.actions = list(actions)
        self.now = 0.0
        self.sleeps = 0

    def sleep(self, seconds: float) -> None:
        self.sleeps += 1
        self.now += seconds
        if self.actions:
            action = self.actions.pop(0)
            if action:
                action()

    def clock(self) -> float:
        return self.now


def run(root: Path, script: Script, **options: object) -> list[Event]:
    events: Iterator[Event] = watch(
        root,
        interval=1.0,
        sleep=script.sleep,
        clock=script.clock,
        **options,  # type: ignore[arg-type]
    )
    return list(events)


def summary(events: list[Event]) -> list[tuple[str, str, list[str], list[str]]]:
    return [
        (
            event.kind,
            event.trigger,
            [finding.code for finding in event.added],
            [finding.code for finding in event.resolved],
        )
        for event in events
    ]


def test_fingerprint_tracks_metadata_and_skips_dependencies(root: Path) -> None:
    first = fingerprint(root)
    assert not first.limited
    for directory in ("node_modules", ".venv", "__pycache__"):
        (root / directory).mkdir()
        (root / directory / "file.py").write_text("x = 1\n")
    (root / "link.py").symlink_to(root / "app.py")
    assert fingerprint(root) == first
    (root / ".env.example").write_text("NAME=\n")
    second = fingerprint(root)
    assert second != first
    touch(root / "app.py", "print('changed')\n")()
    assert fingerprint(root) != second


def test_fingerprint_is_bounded(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(monitor, "MAX_ENTRIES", 1)
    assert fingerprint(root).limited


def test_reports_regressions_and_recoveries_after_files_settle(root: Path) -> None:
    broken = root / "broken.py"
    script = Script(
        touch(broken, "return 1\n"),  # poll sees the change
        touch(broken, "return 1  # still saving\n"),  # first settle poll
        None,  # second settle poll: stable, scan
        broken.unlink,  # poll sees the fix
        None,  # settle, scan
    )

    events = run(root, script, rescan=0, max_scans=3)

    assert summary(events) == [
        ("baseline", "start", [], []),
        ("changed", "files", ["python-syntax"], []),
        ("changed", "files", [], ["python-syntax"]),
    ]
    assert [event.regression for event in events] == [False, True, False]
    assert [(event.errors, event.warnings) for event in events] == [
        (0, 0),
        (1, 0),
        (0, 0),
    ]
    assert script.sleeps == 5


def test_unchanged_results_and_line_moves_do_not_emit_events(root: Path) -> None:
    broken = root / "broken.py"
    broken.write_text("return 1\n")
    script = Script(touch(root / "app.py", "print('edited')\n"), None)
    script.actions += [touch(broken, "\n\nreturn 1\n"), None]

    events = run(root, script, rescan=0, max_scans=3)

    assert summary(events) == [("baseline", "start", [], [])]
    assert events[0].regression is False


def test_interval_rescans_catch_changes_outside_the_repository(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("RD_MONITOR_NEEDED", raising=False)
    (root / ".env.example").write_text("RD_MONITOR_NEEDED=\n")
    script = Script(
        None,
        lambda: monkeypatch.setenv("RD_MONITOR_NEEDED", "set"),
        None,
    )

    events = run(root, script, rescan=3.0, max_scans=2)

    assert summary(events) == [
        ("baseline", "start", [], []),
        ("changed", "interval", [], ["missing-env"]),
    ]
    assert [finding.code for finding in events[0].report.findings] == ["missing-env"]
    assert script.sleeps == 3


def test_records_checkpoints_and_reports_reuse(root: Path) -> None:
    broken = root / "broken.py"
    script = Script(touch(broken, "return 1\n"), None)

    events = run(root, script, rescan=0, record=True, max_scans=2)

    assert [event.checkpoint for event in events] == [1, 1]
    assert [event.checkpoint_reused for event in events] == [False, True]
    entries = environment_history.timeline(root).entries
    assert [entry.checkpoint.captures for entry in entries] == [2]


def test_checkpoint_failures_do_not_stop_monitoring(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(path: Path) -> None:
        raise environment_history.HistoryError("private detail")

    monkeypatch.setattr(environment_history, "capture_checkpoint", fail)
    events = run(root, Script(), record=True, max_scans=1)
    assert events[0].checkpoint is None
    assert events[0].checkpoint_error
    assert "private" not in json.dumps(events[0].to_dict())


def test_cli_json_events_and_exit_status(root: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["watch", str(root), "--json", "--count", "1"])
    assert result.exit_code == 0
    (line,) = result.output.splitlines()
    assert json.loads(line) | {"time": ""} == {
        "event": "baseline",
        "trigger": "start",
        "time": "",
        "errors": 0,
        "warnings": 0,
        "regression": False,
        "added": [],
        "resolved": [],
        "checkpoint": None,
        "checkpoint_error": None,
        "checkpoint_reused": False,
        "watch_limited": False,
    }

    (root / "broken.py").write_text("return 1\n")
    text = runner.invoke(app, ["watch", str(root), "--count", "1", "--record"])
    assert text.exit_code == 1
    assert "Watching" in text.output and "Checkpoint 1 recorded." in text.output

    invalid = runner.invoke(
        app, ["watch", str(root), "--interval", "5", "--rescan", "1"]
    )
    assert invalid.exit_code == 2
    missing = runner.invoke(app, ["watch", str(root / "absent"), "--count", "1"])
    assert missing.exit_code == 2


def test_cli_renders_changes_and_stops_cleanly(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = root / "broken.py"

    def scripted(path: Path, **options: object) -> Iterator[Event]:
        script = Script(touch(broken, "return 1\n"), None)
        yield from watch(
            path,
            interval=1.0,
            rescan=0,
            max_scans=2,
            sleep=script.sleep,
            clock=script.clock,
        )
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "monitor_watch", scripted)
    result = CliRunner().invoke(app, ["watch", str(root)])
    assert result.exit_code == 0
    assert "Files changed: REGRESSION 1 new, 0 resolved." in result.output
    assert "+ ERROR python-syntax" in result.output
    assert result.output.rstrip().endswith("Stopped watching.")
