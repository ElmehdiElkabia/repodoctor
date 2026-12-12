import os
import stat
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor import repairs
from repodoctor.cli import app
from repodoctor.diagnostics import diagnose
from repodoctor.repair_plans import build_plan, prepare_edit

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX file repairs")

ORIGINAL = b'ports = ["5432", 8000] # local services\ndocker = "false"\n'
REPAIRED = b"ports = [5432, 8000] # local services\ndocker = false\n"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    state = tmp_path / "state"
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    root = tmp_path / "repository"
    root.mkdir()
    (root / "repodoctor.toml").write_bytes(ORIGINAL)
    return root, state


def test_dry_run_and_declined_approval_leave_no_state(
    project: tuple[Path, Path],
) -> None:
    root, state = project
    runner = CliRunner()
    for flags, reply in [
        ([], ""),
        (["--dry-run"], ""),
        (["--interactive"], "n\n"),
        (["--interactive"], "\n"),
    ]:
        result = runner.invoke(app, ["fix", str(root), *flags], input=reply)
        assert result.exit_code == 0, result.output
        assert 'ports = ["5432", 8000]' in result.output
        assert "ports = [5432, 8000]" in result.output
        assert "repodoctor fix --interactive" in result.output
        assert "local services" not in result.output
        assert (root / "repodoctor.toml").read_bytes() == ORIGINAL
        assert not state.exists()

    edit = prepare_edit(diagnose(root))
    assert edit
    with pytest.raises(repairs.RepairError, match="approval"):
        repairs.apply(root, edit, approved=False)
    with pytest.raises(repairs.RepairError, match="approval"):
        repairs.rollback(root, "a" * 32, approved=False)
    assert not state.exists()


def test_approved_repair_backup_rescan_and_rollback(project: tuple[Path, Path]) -> None:
    root, state = project
    target = root / "repodoctor.toml"
    target.chmod(0o640)
    runner = CliRunner()
    result = runner.invoke(app, ["fix", str(root), "--interactive"], input="y\n")
    assert result.exit_code == 0, result.output
    assert "Repair applied" in result.output
    assert "Rescan found" in result.output
    assert "invalid-ports" not in {finding.code for finding in diagnose(root).findings}
    assert target.read_bytes() == REPAIRED
    assert stat.S_IMODE(target.stat().st_mode) == 0o640

    (run,) = repairs.history(root)
    assert run.status == "applied"
    (backup,) = state.rglob("*.bak")
    assert backup.read_bytes() == ORIGINAL
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert stat.S_IMODE(backup.parent.stat().st_mode) == 0o700
    assert run.id in runner.invoke(app, ["fix", str(root), "--history"]).output

    arguments = ["fix", str(root), "--rollback", run.id]
    assert runner.invoke(app, arguments, input="n\n").exit_code == 0
    assert target.read_bytes() == REPAIRED
    result = runner.invoke(app, arguments, input="y\n")
    assert result.exit_code == 0, result.output
    assert "Configuration restored" in result.output
    assert target.read_bytes() == ORIGINAL
    assert stat.S_IMODE(target.stat().st_mode) == 0o640
    restored, applied = repairs.history(root)
    assert restored.status == "rolled-back"
    assert restored.related_run == applied.id
    assert restored.errors == 2


def test_failed_write_leaves_original_and_records_attempt(
    project: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, state = project
    edit = prepare_edit(diagnose(root))
    assert edit

    def fail(*args: object) -> None:
        (backup,) = state.rglob("*.bak")
        assert backup.read_bytes() == ORIGINAL
        raise PermissionError

    monkeypatch.setattr(repairs, "_update_file", fail)
    result = CliRunner().invoke(app, ["fix", str(root), "--interactive"], input="y\n")
    assert result.exit_code == 1, result.output
    assert "Could not write the configuration file." in result.output
    (run,) = repairs.history(root)
    assert run.status == "failed"
    assert run.errors == 2
    assert (root / "repodoctor.toml").read_bytes() == ORIGINAL


def test_rollback_preserves_subsequent_edits(project: tuple[Path, Path]) -> None:
    root, _ = project
    target = root / "repodoctor.toml"
    edit = prepare_edit(diagnose(root))
    assert edit
    applied, _ = repairs.apply(root, edit, approved=True)
    content = REPAIRED + b"# concurrent user edit\n"
    target.write_bytes(content)
    result, _ = repairs.rollback(root, applied.id, approved=True)
    assert result.status == "failed"
    assert "changed" in result.message
    assert target.read_bytes() == content


def test_stale_and_forged_repairs_are_rejected(project: tuple[Path, Path]) -> None:
    root, _ = project
    target = root / "repodoctor.toml"
    edit = prepare_edit(diagnose(root))
    assert edit
    forged = replace(
        edit, action=replace(edit.action, path=".env"), replacement=b"secret"
    )
    result, _ = repairs.apply(root, forged, approved=True)
    assert result.status == "failed"
    assert not (root / ".env").exists()
    target.write_bytes(ORIGINAL + b"# edited after preview\n")
    result, _ = repairs.apply(root, edit, approved=True)
    assert result.status == "failed"
    assert target.read_bytes().endswith(b"# edited after preview\n")


def test_repository_command_is_never_executed(
    project: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = project
    target = root / "repodoctor.toml"
    target.write_bytes(
        b'ports = ["touch injected"]\ndocker = "false"\ncommand = "touch injected"\n'
    )

    def blocked(*args: object, **kwargs: object) -> None:
        pytest.fail("Repair attempted to launch a process")

    monkeypatch.setattr(subprocess, "Popen", blocked)
    report = diagnose(root)
    edit = prepare_edit(report)
    assert edit is not None
    actions = build_plan(report, edit)
    assert len([action for action in actions if action.command]) == 1
    assert all("touch injected" not in str(action) for action in actions)
    run, _ = repairs.apply(root, edit, approved=True)
    assert run.status == "applied"
    assert not (root / "injected").exists()
    assert b'ports = ["touch injected"]' in target.read_bytes()


def test_pyproject_repair_and_link_rejection(project: tuple[Path, Path]) -> None:
    root, _ = project
    original = root / "repodoctor.toml"
    original.unlink()
    target = root / "pyproject.toml"
    content = b'[tool.repodoctor]\r\nports = ["5432"]\r\ndocker = "false"\r\n'
    target.write_bytes(content)
    edit = prepare_edit(diagnose(root))
    assert edit is not None
    assert (
        edit.replacement == b"[tool.repodoctor]\r\nports = [5432]\r\ndocker = false\r\n"
    )
    link = root / "other.toml"
    link.hardlink_to(target)
    run, _ = repairs.apply(root, edit, approved=True)
    assert run.status == "failed"
    assert target.read_bytes() == link.read_bytes() == content
    link.unlink()
    target.rename(link)
    target.symlink_to(link)
    assert prepare_edit(diagnose(root)) is None
