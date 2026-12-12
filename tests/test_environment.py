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


def test_dotenv_requires_assignment_and_reports_malformed_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("RD_UNSET", "RD_EMPTY"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env.example").write_text(
        'RD_UNSET\nRD_EMPTY=ignored\nRD_INVALID="unterminated'
    )
    (tmp_path / ".env").write_text("RD_UNSET\nRD_EMPTY=\n")

    findings = diagnose(tmp_path).findings

    assert [
        (item.code, item.path, item.line) for item in findings if "env" in item.code
    ] == [
        ("invalid-env-entry", ".env.example", 3),
        ("missing-env", ".env.example", None),
    ]
    assert next(item for item in findings if item.code == "missing-env").message == (
        "Environment variable RD_UNSET is missing"
    )
    assert "unterminated" not in str(findings)


def test_port_without_a_supported_socket_family_is_unverified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import errno

    def unavailable(*args: object) -> None:
        raise OSError(errno.EAFNOSUPPORT, "not available")

    (tmp_path / "repodoctor.toml").write_text("ports = [8000]")
    monkeypatch.setattr(socket, "socket", unavailable)

    report = diagnose(tmp_path)

    assert [item.code for item in report.findings if item.code.startswith("port-")] == [
        "port-unavailable"
    ]
    assert (
        next(check for check in report.checks if check.id == "ports").status
        == "warning"
    )


def test_source_scan_skips_custom_virtualenv_and_marks_partial_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "sample"')
    (tmp_path / "first.py").write_text("x = 1\n")
    (tmp_path / "second.py").write_text("y = 2\n")
    venv = tmp_path / "custom-venv"
    venv.mkdir()
    (venv / "pyvenv.cfg").touch()
    (venv / "broken.py").write_text("return 42\n")

    complete = diagnose(tmp_path)
    assert complete.files_checked == 2
    assert not complete.findings

    monkeypatch.setattr(python_checks, "_MAX_SOURCE_BYTES", 6)
    partial = diagnose(tmp_path)
    assert partial.files_checked == 1
    assert [item.code for item in partial.findings] == ["python-scan-limited"]


def test_source_entry_limit_reports_partial_scan_before_any_source_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "main.py").touch()
    (tmp_path / "README.md").touch()
    monkeypatch.setattr(python_checks, "_MAX_SCAN_ENTRIES", 1)

    report = diagnose(tmp_path)

    assert report.files_checked == 0
    assert [item.code for item in report.findings] == [
        "missing-metadata",
        "python-scan-limited",
    ]


def test_direct_url_dependency_does_not_pass_on_name_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "requirements.txt").write_text(
        "example @ https://example.invalid/archive.whl\n"
    )
    (tmp_path / "main.py").touch()
    monkeypatch.setattr(
        python_checks, "installed_distributions", lambda: {"example": "1"}
    )

    report = diagnose(tmp_path)

    assert [item.code for item in report.findings] == ["python-dependencies-unverified"]
    assert "example.invalid" not in str(report.to_dict())


@pytest.mark.parametrize(
    "manifest", ['{"name":"first","name":"second"}', '{"number":NaN}']
)
def test_ambiguous_or_nonstandard_json_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, manifest: str
) -> None:
    (tmp_path / "package.json").write_text(manifest)
    monkeypatch.setattr(node, "executable", lambda *_: Path("/trusted/node"))
    monkeypatch.setattr(node, "probe", lambda *_: "v22.1.0")

    report = diagnose(tmp_path)

    assert [item.code for item in report.findings] == ["invalid-manifest"]


@pytest.mark.skipif(os.name != "posix", reason="POSIX executable symlinks")
def test_trusted_runtime_lookup_preserves_executable_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    trusted = tmp_path / "trusted"
    trusted.mkdir()
    shim = trusted / "runtime-shim"
    shim.touch()
    shim.chmod(0o755)
    command = trusted / "node"
    command.symlink_to(shim)
    monkeypatch.setenv("PATH", str(trusted))

    assert executable("node", project) == command


def test_distribution_inventory_uses_the_active_environment() -> None:
    from importlib.metadata import version

    assert python_checks.installed_distributions()["typer"] == version("typer")


def test_unreadable_dotenv_is_unverified_instead_of_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env.example").write_text("RD_REQUIRED=\n")
    (tmp_path / ".env").mkdir()
    monkeypatch.delenv("RD_REQUIRED", raising=False)

    report = diagnose(tmp_path)

    assert [item.code for item in report.findings if item.path == ".env"] == [
        "file-read"
    ]
    assert not any(item.code == "missing-env" for item in report.findings)
    assert not report.has_errors
