import json
import socket
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor.cli import app
from repodoctor.diagnostics import diagnose
from repodoctor.models import (
    CheckResult,
    CheckStatus,
    Dependency,
    Finding,
    RootCauseAnalysis,
)
from repodoctor.root_causes import analyze


def analysis(
    statuses: dict[str, CheckStatus], *links: tuple[str, str]
) -> RootCauseAnalysis:
    checks = [
        CheckResult(name, name, status, (index,) if status != "passed" else ())
        for index, (name, status) in enumerate(statuses.items())
    ]
    findings = [
        Finding(
            "error" if status == "failed" else "warning",
            name,
            f"Observed {name}",
            ".",
            recommendation=f"Verify {name}",
        )
        for name, status in statuses.items()
    ]
    return analyze(checks, findings, (Dependency(*link) for link in links))


def test_cascade_is_ranked_ahead_of_independent_failures() -> None:
    result = analysis(
        {
            "frontend": "failed",
            "backend": "failed",
            "postgres": "failed",
            "docker": "failed",
        },
        ("postgres", "backend"),
        ("backend", "frontend"),
    )
    postgres, docker = result.hypotheses
    assert postgres.check_id == "postgres"
    assert postgres.observation == "failed"
    assert postgres.affected_check_ids == ("backend", "frontend")
    assert postgres.evidence_indexes == (2, 1, 0)
    assert postgres.next_steps[0] == "Verify postgres"
    assert "plausible" in postgres.explanation
    assert docker.check_id == "docker"
    assert docker.affected_check_ids == ()


def test_dependency_cycle_keeps_both_possible_causes() -> None:
    statuses: dict[str, CheckStatus] = {"b": "failed", "a": "failed", "c": "failed"}
    edges = (("a", "b"), ("b", "a"), ("b", "c"), ("a", "a"))
    result = analysis(statuses, *edges)
    assert result == analysis(statuses, *reversed(edges), edges[0])
    assert [item.check_id for item in result.hypotheses] == ["a", "b"]
    assert result.hypotheses[0].affected_check_ids == ("b", "c")
    assert all("cycle" in item.explanation for item in result.hypotheses)

    self_cycle = analysis({"a": "failed"}, ("a", "a")).hypotheses[0]
    assert self_cycle.affected_check_ids == ()
    assert "cycle" in self_cycle.explanation


@pytest.mark.parametrize("middle", ["warning", "passed"])
def test_gap_does_not_link_failures(middle: CheckStatus) -> None:
    result = analysis(
        {"backend": middle, "postgres": "failed", "frontend": "failed"},
        ("postgres", "backend"),
        ("backend", "frontend"),
        ("missing", "frontend"),
    )
    assert len(result.dependencies) == 2
    assert [item.check_id for item in result.hypotheses[:2]] == ["frontend", "postgres"]
    assert all(not item.affected_check_ids for item in result.hypotheses)
    if middle == "warning":
        assert result.hypotheses[2].observation == "warning"
        assert result.hypotheses[2].evidence_indexes == (0,)
    else:
        assert len(result.hypotheses) == 2


def test_configured_services_appear_in_cli_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "repodoctor.toml").write_text("""
[services]
PostgreSQL = 5432
backend = 8000
frontend = 3000
unknown = 3001

[dependencies]
"service:backend" = ["service:PostgreSQL"]
"service:frontend" = ["service:backend"]
""")
    probes: list[tuple[str, int]] = []

    def connect(address: tuple[str, int], timeout: float) -> socket.socket:
        assert timeout == 0.25
        probes.append(address)
        if address[1] == 3001:
            raise TimeoutError
        raise ConnectionRefusedError

    monkeypatch.setattr(socket, "create_connection", connect)
    runner = CliRunner()
    result = runner.invoke(app, ["explain", str(tmp_path), "--json"])
    assert result.exit_code == 1, result.output
    report = json.loads(result.output)
    assert probes == [("127.0.0.1", port) for port in (5432, 8000, 3000, 3001)]
    first = report["root_cause_analysis"]["hypotheses"][0]
    assert first["check_id"] == "service:PostgreSQL"
    assert first["affected_check_ids"] == ["service:backend", "service:frontend"]
    assert [report["findings"][i]["code"] for i in first["evidence_indexes"]] == [
        "service-connection-refused"
    ] * 3
    assert any(
        finding["code"] == "service-unverified" for finding in report["findings"]
    )
    assert "PostgreSQL" in runner.invoke(app, ["explain", str(tmp_path)]).output


def test_invalid_graph_reports_configuration_error(tmp_path: Path) -> None:
    (tmp_path / "repodoctor.toml").write_text("""
[services]
invalid = true

[dependencies]
"node-runtime" = [["environment"]]
""")
    report = diagnose(tmp_path)
    assert {"invalid-services", "invalid-dependency-graph"} <= {
        finding.code for finding in report.findings
    }
    assert report.root_cause_analysis.dependencies == ()
