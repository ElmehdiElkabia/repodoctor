import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from rich.text import Text

from repodoctor import diagnose
from repodoctor.checks import environments, node
from repodoctor.checks import python as python_checks
from repodoctor.checks.tools import executable


def test_mixed_project_reports_runtime_versions_and_dependencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "engines": {"node": "^20.1.0 || >=22 <23"},
                "dependencies": {
                    "@example/missing": "1",
                    "installed": "1",
                    "optional": "1",
                },
                "optionalDependencies": {"optional": "1"},
            }
        )
    )
    installed = tmp_path / "node_modules" / "installed"
    installed.mkdir(parents=True)
    (installed / "package.json").write_text("{}")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nrequires-python = ">=3.99"\n'
        'dependencies = ["missing", "present>=2", "skip; python_version < \'3\'"]\n'
    )
    (tmp_path / "main.py").touch()
    monkeypatch.setattr(node, "executable", lambda *_: Path("/trusted/node"))
    monkeypatch.setattr(node, "probe", lambda *_: "v20.0.0")
    monkeypatch.setattr(
        python_checks, "installed_distributions", lambda: {"present": "1"}
    )

    report = diagnose(tmp_path)

    assert report.projects == ("python", "node")
    assert {issue.code for issue in report.findings} == {
        "python-version",
        "missing-python-dependency",
        "python-dependency-version",
        "node-version",
        "missing-node-dependency",
    }
    assert all(issue.recommendation for issue in report.findings)
    assert "@example/missing" in str(report.to_dict())
    assert "optional" not in str(report.to_dict())


@pytest.mark.parametrize("version", ["v20.5.0", "v22.1.0"])
def test_supported_node_ranges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str
) -> None:
    (tmp_path / "package.json").write_text(
        '{"engines": {"node": "^20.1.0 || >=22 <23"}}'
    )
    monkeypatch.setattr(node, "executable", lambda *_: Path("/trusted/node"))
    monkeypatch.setattr(node, "probe", lambda *_: version)
    assert not diagnose(tmp_path).findings


def test_node_alias_is_reported_without_printing_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".nvmrc").write_text("lts/*\n")
    monkeypatch.setattr(node, "executable", lambda *_: Path("/trusted/node"))
    monkeypatch.setattr(node, "probe", lambda *_: "v22.1.0")
    report = diagnose(tmp_path)
    assert [item.code for item in report.findings] == ["node-version-unverified"]
    assert "lts/*" not in str(report.to_dict())


def test_env_variable_names_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env.example").write_text(
        "export RD_REQUIRED=template-secret\nRD_SHELL=another-secret\n"
        'RD_LOCAL="multiline secret\nNOT_A_VARIABLE=hidden-secret"\n'
    )
    (tmp_path / ".env").write_text("RD_LOCAL=private-value\n")
    monkeypatch.delenv("RD_REQUIRED", raising=False)
    monkeypatch.setenv("RD_SHELL", "shell-secret")

    report = diagnose(tmp_path)

    missing = [
        issue.message for issue in report.findings if issue.code == "missing-env"
    ]
    assert missing == ["Environment variable RD_REQUIRED is missing"]
    assert "secret" not in json.dumps(report.to_dict())
    assert "private-value" not in json.dumps(report.to_dict())
    assert "NOT_A_VARIABLE" not in json.dumps(report.to_dict())


def test_occupied_port_and_docker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(environments, "executable", lambda *_: Path("/trusted/docker"))

    def fake_probe(tool: Path, *args: str) -> None:
        calls.append((tool.name, *args))

    monkeypatch.setattr(environments, "probe", fake_probe)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        (tmp_path / "repodoctor.toml").write_text(
            f"ports = [{port}, {port}]\ndocker = true\n"
        )
        report = diagnose(tmp_path)

    assert [issue.code for issue in report.findings].count("port-occupied") == 1
    assert "docker-unavailable" in {issue.code for issue in report.findings}
    assert calls[0][1] == "--host"
    assert calls[0][-3:] == ("version", "--format", "{{.Server.Version}}")


def test_executable_ignores_paths_in_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    local = project / "node"
    local.write_text("untrusted")
    local.chmod(0o755)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "node").symlink_to(local)
    monkeypatch.chdir(project)
    monkeypatch.setenv("PATH", os.pathsep.join((".", str(project), str(outside))))
    assert executable("node", project) is None


def test_explain_shows_recommendations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env.example").write_text("RD_REQUIRED=private-example")
    monkeypatch.delenv("RD_REQUIRED", raising=False)
    result = subprocess.run(
        [sys.executable, "-m", "repodoctor", "explain", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "COLUMNS": "150"},
    )
    assert result.returncode == 1
    output = Text.from_ansi(result.stdout).plain
    assert "Recommended action" in output
    assert "Set RD_REQUIRED" in output
    assert "private-example" not in output + Text.from_ansi(result.stderr).plain


def test_cli_invalid_option_has_no_traceback() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "repodoctor", "scan", "--unknown-option"],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "FORCE_COLOR": "1"},
    )
    error = Text.from_ansi(result.stderr).plain
    assert result.returncode == 2
    assert "--unknown-option" in error
    assert "Traceback" not in error


def test_unverifiable_python_requirements_do_not_abort_scan(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text(
        "example; os_name ~= 'unsupported'\n-r other.txt\n"
    )
    (tmp_path / "app.py").touch()
    report = diagnose(tmp_path)
    assert [finding.code for finding in report.findings] == [
        "python-dependencies-unverified"
    ]
