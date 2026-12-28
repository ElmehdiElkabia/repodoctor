"""RepoDoctor Labs: opt-in experiments isolated from the stable report."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from repodoctor import labs
from repodoctor.cli import COMMANDS, app, main
from repodoctor.diagnostics import diagnose
from repodoctor.lab_models import ExperimentResult
from repodoctor.models import Finding, Report
from repodoctor.project import Project

runner = CliRunner()

MANIFEST = {
    "name": "demo",
    "version": "1.0.0",
    "dependencies": {"is-number": "^7.0.0"},
    "devDependencies": {"is-odd": "^3.0.0"},
}


def _lock(packages: dict[str, Any] | None = None, version: int = 3) -> dict[str, Any]:
    entries: dict[str, Any] = {
        "": {
            "name": "demo",
            "version": "1.0.0",
            "dependencies": {"is-number": "^7.0.0"},
            "devDependencies": {"is-odd": "^3.0.0"},
        },
        "node_modules/is-number": {"version": "7.0.0"},
        "node_modules/is-odd": {"version": "3.0.1", "dev": True},
    }
    entries.update(packages or {})
    return {"name": "demo", "lockfileVersion": version, "packages": entries}


def _project(
    root: Path,
    manifest: dict[str, Any] | None = None,
    lock: dict[str, Any] | None = None,
    *,
    labs_setting: str = '["lockfile-sync"]',
    lockfile: str = "package-lock.json",
) -> Path:
    (root / "package.json").write_text(json.dumps(manifest or MANIFEST))
    if lock is not None:
        (root / lockfile).write_text(json.dumps(lock))
    (root / "repodoctor.toml").write_text(f"labs = {labs_setting}\n")
    return root


def _result(root: Path) -> ExperimentResult:
    report = diagnose(root)
    assert [result.id for result in report.labs.experiments] == ["lockfile-sync"]
    return report.labs.experiments[0]


def _codes(result: ExperimentResult) -> list[str]:
    return [finding.code for finding in result.findings]


def _stable(report: Report) -> dict[str, Any]:
    data = report.to_dict()
    data.pop("labs")
    return data


# Isolation -----------------------------------------------------------------


def test_labs_are_off_by_default(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(json.dumps(MANIFEST))
    report = diagnose(tmp_path)
    assert report.labs.enabled == ()
    assert report.to_dict()["labs"] == {"enabled": [], "experiments": [], "notices": []}


def test_enabling_labs_never_changes_the_stable_report(tmp_path: Path) -> None:
    drifted = dict(MANIFEST, dependencies={"is-number": "^6.0.0", "new-dep": "^1.0.0"})
    (tmp_path / "on").mkdir()
    on = _project(tmp_path / "on", drifted, _lock())
    off = tmp_path / "off"
    off.mkdir()
    (off / "package.json").write_text(json.dumps(drifted))
    (off / "package-lock.json").write_text(json.dumps(_lock()))
    (off / "repodoctor.toml").write_text("")
    with_labs, without = diagnose(on), diagnose(off)
    assert with_labs.labs.experiments[0].status == "failed"
    assert _stable(with_labs) | {"root": ""} == _stable(without) | {"root": ""}
    assert with_labs.has_errors == without.has_errors
    assert main(["scan", str(on)]) == main(["scan", str(off)])


def test_labs_setting_problems_never_become_findings(tmp_path: Path) -> None:
    baseline = diagnose(_project(tmp_path, lock=_lock(), labs_setting="[]"))
    for setting in (
        '"lockfile-sync"',
        "[1]",
        '["bad name"]',
        "[" + ", ".join(['"a"'] * 17) + "]",
    ):
        (tmp_path / "repodoctor.toml").write_text(f"labs = {setting}\n")
        report = diagnose(tmp_path)
        assert report.findings == baseline.findings
        assert report.labs.enabled == ()
        assert len(report.labs.notices) == 1
        assert "repodoctor.toml" in report.labs.notices[0]


def test_unknown_experiments_are_noted_and_duplicates_dropped(tmp_path: Path) -> None:
    _project(
        tmp_path,
        lock=_lock(),
        labs_setting='["future-idea", "lockfile-sync", "lockfile-sync"]',
    )
    report = diagnose(tmp_path)
    assert report.labs.enabled == ("future-idea", "lockfile-sync")
    assert [result.id for result in report.labs.experiments] == ["lockfile-sync"]
    assert report.labs.notices == ("Unknown experiment 'future-idea' was ignored.",)


def test_pyproject_configuration(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(json.dumps(MANIFEST))
    (tmp_path / "package-lock.json").write_text(json.dumps(_lock()))
    (tmp_path / "pyproject.toml").write_text(
        '[tool.repodoctor]\nlabs = ["lockfile-sync"]\n'
    )
    assert diagnose(tmp_path).labs.experiments[0].status == "passed"


def _boom(project: Project) -> labs.Outcome:
    raise ValueError("internal detail that must not leak")


def test_a_failing_experiment_is_skipped_without_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    experiment = labs.Experiment("lockfile-sync", "Lockfile sync", "test", _boom)
    monkeypatch.setitem(labs.EXPERIMENTS, "lockfile-sync", experiment)
    result = _result(_project(tmp_path, lock=_lock()))
    assert result.status == "skipped"
    assert result.notes == (
        "The experiment stopped unexpectedly (ValueError) and was skipped.",
    )
    assert "internal detail" not in json.dumps(diagnose(tmp_path).to_dict())


def _reads_unsafely(project: Project) -> labs.Outcome:
    project.text("unreadable.json")  # records a file-read finding on the project
    return labs.Outcome()


def test_findings_an_experiment_records_on_the_project_stay_in_labs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    experiment = labs.Experiment(
        "lockfile-sync", "Lockfile sync", "test", _reads_unsafely
    )
    monkeypatch.setitem(labs.EXPERIMENTS, "lockfile-sync", experiment)
    (tmp_path / "unreadable.json").write_bytes(b"\xff\xfe\xfa")
    report = diagnose(_project(tmp_path, lock=_lock()))
    assert "file-read" not in {finding.code for finding in report.findings}
    assert _codes(report.labs.experiments[0]) == ["file-read"]


def _many(project: Project) -> labs.Outcome:
    return labs.Outcome(
        tuple(Finding("warning", "x", f"item {index}", ".") for index in range(150))
    )


def test_results_are_capped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        labs.EXPERIMENTS,
        "lockfile-sync",
        labs.Experiment("lockfile-sync", "L", "t", _many),
    )
    result = _result(_project(tmp_path, lock=_lock()))
    assert len(result.findings) == labs.MAX_FINDINGS
    assert result.notes[-1] == "Only the first 100 results are shown."


# Lockfile sync, mirroring scenarios verified against npm 10 `npm ci` --------


def test_lockfile_in_sync_passes(tmp_path: Path) -> None:
    result = _result(_project(tmp_path, lock=_lock()))
    assert (result.status, result.findings, result.notes) == ("passed", (), ())


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"dependencies": {"is-number": "^6.0.0"}}, ["version-not-satisfied"]),
        (
            {"dependencies": {"is-number": "^7.0.0", "is-even": "^1.0.0"}},
            ["not-in-lockfile"],
        ),
        ({"peerDependencies": {"is-even": "^1.0.0"}}, ["not-in-lockfile"]),
        ({"optionalDependencies": {"is-even": "^1.0.0"}}, ["not-in-lockfile"]),
        (
            {"devDependencies": {"is-odd": "^4.0.0 || ^5.0.0"}},
            ["version-not-satisfied"],
        ),
        # npm ci installs in these cases.
        ({"dependencies": {"is-number": "7.x"}}, []),
        ({"dependencies": {"is-number": ">=7.0.0 <7.0.1"}}, []),
        (
            {
                "peerDependencies": {"is-even": "^1.0.0"},
                "peerDependenciesMeta": {"is-even": {"optional": True}},
            },
            [],
        ),
        (
            {
                "dependencies": {"is-number": "^7.0.0", "is-odd": "^3.0.0"},
                "devDependencies": {},
            },
            [],
        ),
    ],
)
def test_lockfile_drift(
    tmp_path: Path, change: dict[str, Any], expected: list[str]
) -> None:
    result = _result(_project(tmp_path, dict(MANIFEST, **change), _lock()))
    assert _codes(result) == expected
    assert result.status == ("failed" if expected else "passed")


def test_entries_no_longer_declared_are_stale_warnings(tmp_path: Path) -> None:
    manifest = {
        key: value for key, value in MANIFEST.items() if key != "devDependencies"
    }
    result = _result(_project(tmp_path, manifest, _lock()))
    assert _codes(result) == ["stale-lockfile-entry"]
    assert result.status == "warning"


def test_tags_links_and_sources_are_not_compared_or_echoed(tmp_path: Path) -> None:
    token = "ghp_" + "x" * 36  # synthetic, assembled at runtime
    manifest = dict(
        MANIFEST,
        dependencies={
            "is-number": "latest",
            "private": f"git+https://{token}@github.com/acme/private.git",
            "workspace-a": "*",
        },
    )
    lock = _lock(
        {
            "node_modules/private": {
                "version": "1.0.0",
                "resolved": "git+ssh://example",
            },
            "node_modules/workspace-a": {"resolved": "packages/a", "link": True},
        }
    )
    lock["packages"][""]["dependencies"] = manifest["dependencies"]
    root = _project(tmp_path, manifest, lock)
    result = _result(root)
    assert result.status == "passed"
    assert result.notes == (
        (
            "3 declared dependencies use a dist-tag, alias, link, or non-registry source "
            "and were not compared."
        ),
    )
    assert token not in json.dumps(diagnose(root).to_dict())


def test_unsatisfied_messages_name_the_locked_version_only(tmp_path: Path) -> None:
    manifest = dict(MANIFEST, dependencies={"is-number": "^6.0.0"})
    result = _result(_project(tmp_path, manifest, _lock()))
    assert result.findings[0].message == (
        "package-lock.json locks is-number at 7.0.0, outside its package.json dependencies range"
    )
    assert "^6.0.0" not in json.dumps([finding.message for finding in result.findings])


def test_shrinkwrap_takes_precedence(tmp_path: Path) -> None:
    _project(tmp_path, lock=_lock(), lockfile="npm-shrinkwrap.json")
    (tmp_path / "package-lock.json").write_text("{ not json")
    result = _result(tmp_path)
    assert result.status == "passed"


@pytest.mark.parametrize(
    ("setup", "note"),
    [
        (
            lambda root: None,
            "No lockfile found, so installs resolve the newest matching versions.",
        ),
        (
            lambda root: (root / "yarn.lock").write_text("# yarn\n"),
            "Only npm lockfiles are compared so far; yarn.lock was not checked.",
        ),
        (
            lambda root: (root / "package-lock.json").write_text(
                json.dumps({"lockfileVersion": 1, "dependencies": {}})
            ),
            (
                "package-lock.json uses lockfileVersion 1; only versions 2 and 3 "
                "(npm 7 and newer) are compared."
            ),
        ),
    ],
)
def test_unsupported_setups_are_skipped_with_a_note(
    tmp_path: Path, setup: Any, note: str
) -> None:
    _project(tmp_path)
    setup(tmp_path)
    result = _result(tmp_path)
    assert (result.status, result.findings, result.notes) == ("skipped", (), (note,))


def test_no_package_json_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "repodoctor.toml").write_text('labs = ["lockfile-sync"]\n')
    (tmp_path / "app.py").write_text("print('hi')\n")
    assert _result(tmp_path).status == "skipped"


def test_lockfiles_from_several_package_managers_warn(tmp_path: Path) -> None:
    _project(tmp_path, lock=_lock())
    (tmp_path / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n")
    result = _result(tmp_path)
    assert _codes(result) == ["multiple-lockfiles"]
    assert result.findings[0].message.endswith("package-lock.json, pnpm-lock.yaml")


def test_unreadable_lockfiles_warn(tmp_path: Path) -> None:
    _project(tmp_path)
    (tmp_path / "package-lock.json").write_text('{"a": 1,\n<<<<<<< HEAD\n')
    assert _codes(_result(tmp_path)) == ["unreadable-lockfile"]


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks unavailable")
def test_symlinked_lockfiles_are_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps(_lock()))
    root = tmp_path / "project"
    root.mkdir()
    _project(root)
    (root / "package-lock.json").symlink_to(outside)
    assert _codes(_result(root)) == ["unreadable-lockfile"]


def test_large_lockfiles_are_read_without_stable_findings(tmp_path: Path) -> None:
    lock = _lock(
        {f"node_modules/pkg-{index}": {"version": "1.0.0"} for index in range(60_000)}
    )
    _project(tmp_path, lock=lock)
    assert (tmp_path / "package-lock.json").stat().st_size > 2 * 1024 * 1024
    report = diagnose(tmp_path)
    assert report.labs.experiments[0].status == "passed"
    assert "file-read" not in {finding.code for finding in report.findings}


# CLI -----------------------------------------------------------------------


def test_scan_shows_labs_separately_with_the_same_exit_code(tmp_path: Path) -> None:
    root = _project(
        tmp_path, dict(MANIFEST, dependencies={"is-number": "^6.0.0"}), _lock()
    )
    result = runner.invoke(app, ["explain", str(root)])
    assert (
        "Labs (experimental, not counted in the results or exit code)" in result.output
    )
    assert "FAIL Lockfile sync" in result.output
    assert "npm install" in result.output
    assert result.exit_code == (1 if diagnose(root).has_errors else 0)
    data = json.loads(runner.invoke(app, ["scan", str(root), "--json"]).output)
    assert (
        data["labs"]["experiments"][0]["findings"][0]["code"] == "version-not-satisfied"
    )


def test_scan_output_has_no_labs_section_by_default(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(json.dumps(MANIFEST))
    assert "Labs" not in runner.invoke(app, ["scan", str(tmp_path)]).output


def test_labs_command_lists_experiments(tmp_path: Path) -> None:
    _project(tmp_path, labs_setting='["lockfile-sync", "future-idea"]')
    text = runner.invoke(app, ["labs", str(tmp_path)])
    assert text.exit_code == 0
    assert "lockfile-sync" in text.output and "future-idea" in text.output
    data = json.loads(runner.invoke(app, ["labs", str(tmp_path), "--json"]).output)
    assert data["experiments"][0]["id"] == "lockfile-sync"
    assert data["experiments"][0]["enabled"] is True
    assert data["unknown"] == ["future-idea"]
    assert main(["labs", str(tmp_path), "--json"]) == 0


def _command_names() -> Iterator[str]:
    for command in app.registered_commands:
        assert command.callback is not None
        yield command.name or command.callback.__name__.replace("_", "-")


def test_every_command_is_routed_by_main() -> None:
    assert set(_command_names()) == COMMANDS
