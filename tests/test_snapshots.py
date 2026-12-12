import json
import socket
from dataclasses import replace
from pathlib import Path
from types import TracebackType
from typing import Any

import pytest
from typer.testing import CliRunner

from repodoctor.checks import environments, node
from repodoctor.checks import python as python_checks
from repodoctor.cli import app
from repodoctor.snapshot_diff import compare
from repodoctor.snapshot_models import (
    MAX_SNAPSHOT_BYTES,
    Platform,
    Snapshot,
    SnapshotError,
    VersionObservation,
    parse_snapshot,
)
from repodoctor.snapshots import capture, encode_snapshot


def test_capture_records_only_sanitized_observations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "pyproject.toml").write_text("""
[project]
requires-python = ">=3"
dependencies = ["Example_Pkg>=1", "Absent", "Old>=3"]
""")
    (tmp_path / "package.json").write_text(
        '{"engines":{"node":">=22"},"dependencies":{"react":"^19","missing":"*","outside":"*"}}'
    )
    manifest = tmp_path / "node_modules" / "react" / "package.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        '{"version":"19.2.0+node-secret","token":"npm-metadata-secret"}'
    )
    external = tmp_path.parent / (tmp_path.name + "-external-node")
    external.mkdir()
    (external / "package.json").write_text('{"version":"1.2.3-external-secret"}')
    (manifest.parent.parent / "outside").symlink_to(external, target_is_directory=True)
    (tmp_path / ".env.example").write_text(
        "PRESENT=template-secret\nMISSING=example-secret\nLOCAL=sample-secret\n"
    )
    (tmp_path / ".env").write_text(
        "LOCAL=dotenv-secret\nUNDECLARED=private-name-value\n"
    )
    (tmp_path / "repodoctor.toml").write_text("ports = [8765]\n")
    (tmp_path / "compose.yaml").write_text("""
services:
  db:
    image: private-registry/example:registry-secret
    ports: ["127.0.0.1:15432:5432"]
  internal:
    expose: ["8080"]
  external:
    ports: ["192.0.2.10:18000:8080"]
""")
    monkeypatch.setenv("PRESENT", "shell-secret")
    monkeypatch.setenv("UNRELATED", "unrelated-secret")
    monkeypatch.delenv("MISSING", raising=False)
    monkeypatch.setattr(node, "runtime_version", lambda _: "v22.2.0+runtime-secret")
    monkeypatch.setattr(
        python_checks,
        "installed_distributions",
        lambda: {
            "example-pkg": "1.2.0+python-secret",
            "old": "2.0",
            "undeclared": "4.0",
        },
    )
    monkeypatch.setattr(environments, "executable", lambda *_: Path("/trusted/docker"))
    monkeypatch.setattr(environments, "probe", lambda *_: "20.0.0")
    monkeypatch.setattr(environments, "check_port", lambda _: iter(()))

    class Listener:
        def __enter__(self) -> None:
            return None

        def __exit__(
            self,
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            tb: TracebackType | None,
        ) -> None:
            return None

    def connect(address: tuple[str, int], timeout: float) -> Listener:
        assert address == ("127.0.0.1", 15432)
        assert timeout == 0.15
        return Listener()

    monkeypatch.setattr(socket, "create_connection", connect)
    snapshot = capture(tmp_path)
    assert snapshot.environment == {
        "PRESENT": "present",
        "MISSING": "missing",
        "LOCAL": "present",
    }
    assert snapshot.runtimes["node"] == VersionObservation("available", "22.2.0")
    assert snapshot.dependencies == {
        "python:example-pkg": VersionObservation("available", "1.2.0"),
        "python:absent": VersionObservation("missing"),
        "python:old": VersionObservation("incompatible", "2.0"),
        "node:react": VersionObservation("available", "19.2.0"),
        "node:missing": VersionObservation("missing"),
        "node:outside": VersionObservation("unknown"),
    }
    assert snapshot.ports == {"8765": "free"}
    assert snapshot.services == {
        "docker": "available",
        "compose:db": "listening",
        "compose:external": "unknown",
        "compose:internal": "unknown",
    }
    encoded = encode_snapshot(snapshot)
    assert parse_snapshot(encoded) == snapshot
    for private in (
        "secret",
        "UNRELATED",
        "UNDECLARED",
        str(tmp_path),
        "private-registry",
        "/trusted",
    ):
        assert private not in encoded


def _empty() -> Snapshot:
    return Snapshot(Platform("linux", "x86_64"), {}, {}, {}, {}, {})


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", True),
        ("schema_version", 2),
        ("platform", {"os": "linux", "architecture": "arm64", "hostname": "private"}),
        ("environment", {"API_KEY": {"value": "private"}}),
        ("environment", {"<script>": "present"}),
        ("ports", {"65536": "free"}),
        ("ports", {"080": "occupied"}),
        ("services", {"docker": "listening"}),
        (
            "dependencies",
            {"node:../../secret": {"status": "available", "version": "1.0.0"}},
        ),
        ("runtimes", {"node": {"status": "available", "version": "22.1.0+private"}}),
        ("runtimes", {"node": {"status": "available", "version": None}}),
        ("extra", "private"),
    ],
)
def test_schema_rejects_untrusted_shapes(field: str, value: Any) -> None:
    raw = _empty().to_dict()
    raw[field] = value
    with pytest.raises(SnapshotError) as error:
        parse_snapshot(json.dumps(raw))
    assert "private" not in str(error.value)


def test_rejects_duplicate_keys_and_oversized_inputs() -> None:
    data = encode_snapshot(_empty())
    with pytest.raises(SnapshotError, match="unique"):
        parse_snapshot(
            data.replace('"environment":{}', '"environment":{},"environment":{}')
        )
    with pytest.raises(SnapshotError, match="512 KiB"):
        parse_snapshot(b" " * (MAX_SNAPSHOT_BYTES + 1))


def test_semantic_comparison_classifies_availability_and_platform_differences() -> None:
    before = replace(
        _empty(),
        runtimes={"python": VersionObservation("available", "3.11.0")},
        dependencies={"node:react": VersionObservation("available", "19.1.0")},
        environment={
            "REQUIRED": "present",
            "CONDITIONAL": "present",
            "UNCERTAIN": "present",
        },
        ports={"8080": "free"},
        services={"docker": "available", "compose:db": "listening"},
    )
    after = replace(
        before,
        platform=Platform("darwin", "arm64"),
        runtimes={"python": VersionObservation("available", "3.11")},
        dependencies={"node:react": VersionObservation("available", "19.2.0")},
        environment={"REQUIRED": "missing", "UNCERTAIN": "unknown"},
        ports={"8080": "occupied"},
        services={"docker": "available", "compose:db": "not-listening"},
    )
    rows = compare(before, after)
    assert [row.name for row in rows if row.relevance == "impact"] == [
        "REQUIRED",
        "compose:db",
        "8080",
    ]
    by_name = {row.name: row for row in rows}
    assert by_name["python"].relevance == "same"
    assert (
        by_name["Operating system"].relevance
        == by_name["Architecture"].relevance
        == "context"
    )
    assert by_name["node:react"].relevance == "review"
    assert by_name["CONDITIONAL"].candidate == "Not recorded"
    assert (
        by_name["CONDITIONAL"].relevance == by_name["UNCERTAIN"].relevance == "review"
    )
    assert by_name["REQUIRED"].candidate == "missing"
    assert all(row.action for row in rows if row.relevance in ("impact", "review"))
    assert compare(after, before)[0].baseline == rows[0].candidate


def test_cli_exports_compares_and_does_not_overwrite(tmp_path: Path) -> None:
    runner = CliRunner()
    baseline, candidate = tmp_path / "a.json", tmp_path / "b.json"
    args = ["snapshot", str(tmp_path), "--output", str(baseline)]
    assert runner.invoke(app, args).exit_code == 0
    content = baseline.read_text()
    assert runner.invoke(app, args).exit_code == 2
    assert baseline.read_text() == content
    other = replace(parse_snapshot(content), environment={"NEW_NAME": "missing"})
    candidate.write_text(encode_snapshot(other))
    result = runner.invoke(app, ["diff", str(baseline), str(candidate), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)[0]["relevance"] == "review"
    candidate.write_text('{"schema_version":2,"private":"don\'t echo"}')
    result = runner.invoke(app, ["diff", str(baseline), str(candidate)])
    assert result.exit_code == 2
    assert "Candidate" in result.output and "private" not in result.output
