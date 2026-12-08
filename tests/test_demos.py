"""Verify the committed onboarding examples against their documented findings."""

import shutil
import socket
from pathlib import Path

import pytest

from repodoctor import diagnose
from repodoctor.checks import node
from repodoctor.checks import python as python_checks

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def copy_demo(name: str, destination: Path, *files: str) -> Path:
    destination.mkdir()
    for filename in files:
        shutil.copyfile(EXAMPLES / name / filename, destination / filename)
    return destination


def test_python_demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = copy_demo(
        "python-onboarding",
        tmp_path / "python",
        "pyproject.toml",
        ".env.example",
        "app.py",
    )
    monkeypatch.delenv("REPODOCTOR_DEMO_DATABASE_URL", raising=False)
    monkeypatch.setattr(python_checks, "installed_distributions", dict)

    report = diagnose(project)

    assert {finding.code for finding in report.findings} == {
        "python-version",
        "missing-python-dependency",
        "missing-env",
    }
    assert report.files_checked == 1


def test_node_demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = copy_demo(
        "node-onboarding",
        tmp_path / "node",
        "package.json",
        ".env.example",
        "repodoctor.toml",
    )
    monkeypatch.delenv("REPODOCTOR_DEMO_API_URL", raising=False)
    monkeypatch.setattr(node, "executable", lambda *_: Path("/trusted/node"))
    monkeypatch.setattr(node, "probe", lambda *_: "v22.13.0")

    # Use an ephemeral port so tests can run beside the interactive demo.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        (project / "repodoctor.toml").write_text(f"ports = [{port}]\n")
        report = diagnose(project)

    assert {finding.code for finding in report.findings} == {
        "node-version",
        "missing-node-dependency",
        "missing-env",
        "port-occupied",
    }
