import errno
import json
import socket
from pathlib import Path
from typing import Any

import pytest

from repodoctor import diagnose
from repodoctor.checks import environments, node
from repodoctor.checks import python as python_checks

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "dependency-map"


def test_demo_maps_declared_and_inferred_relationships(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(node, "executable", lambda *_: Path("/trusted/node"))
    monkeypatch.setattr(node, "probe", lambda *_: "v22.13.0")
    monkeypatch.setattr(environments, "executable", lambda *_: Path("/trusted/docker"))
    monkeypatch.setattr(environments, "probe", lambda *_: "26.0.0")
    monkeypatch.setattr(python_checks, "installed_distributions", dict)

    report = diagnose(EXAMPLE)
    graph = report.dependency_map
    nodes = {node.id: node for node in graph.nodes}
    assert nodes["framework:node:next"].kind == "frontend"
    assert nodes["framework:python:flask"].kind == "backend"
    assert nodes["framework:python:flask"].state == "failed"
    assert report.findings[nodes["framework:python:flask"].finding_indexes[0]].code == (
        "missing-python-dependency"
    )
    assert nodes["docker"].state == "healthy"
    assert nodes["service:db"].technology == "PostgreSQL"
    assert nodes["service:cache"].kind == "cache"
    assert nodes["service:db"].state == "unknown"
    assert nodes["service:cache:port:tcp:6379"].state == "unknown"
    assert nodes["port:tcp:18080"].check_ids == ("ports",)

    edges = {(edge.source, edge.target, edge.confidence) for edge in graph.edges}
    assert ("service:api", "service:db", "verified") in edges
    assert ("service:api", "project", "verified") in edges
    assert ("service:api", "port:tcp:18080", "verified") in edges
    assert ("framework:python:flask", "service:db", "inferred") in edges
    assert ("framework:python:flask", "service:cache", "inferred") in edges
    assert "POSTGRES_PASSWORD" not in json.dumps(report.to_dict()["dependency_map"])


def test_port_keeps_only_its_own_diagnostic_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        busy = listener.getsockname()[1]
        unverified = 45679 if busy != 45679 else 45680
        (tmp_path / "repodoctor.toml").write_text(f"ports = [{busy}, {unverified}]")

        class PortProbe(socket.socket):
            def bind(self, address: Any) -> None:
                if address[1] == unverified:
                    raise OSError(errno.EACCES, "port check unavailable")
                super().bind(address)

        monkeypatch.setattr(socket, "socket", PortProbe)
        report = diagnose(tmp_path)

    nodes = {node.id: node for node in report.dependency_map.nodes}
    assert nodes[f"port:tcp:{busy}"].state == "failed"
    assert nodes[f"port:tcp:{unverified}"].state == "warning"
    indexes = nodes[f"port:tcp:{unverified}"].finding_indexes
    assert [report.findings[index].code for index in indexes] == ["port-unavailable"]


def test_compose_long_ports_and_ambiguous_datastore_clients(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("psycopg>=3\nredis>=6\n")
    (tmp_path / "repodoctor.toml").write_text("docker = false")
    (tmp_path / "compose.yaml").write_text(
        """services:
  api:
    depends_on:
      db:
        condition: service_started
    ports:
      - target: 8000
        published: "18080"
        host_ip: 127.0.0.1
      - target: 53
        published: 1053
        protocol: udp
      - "127.0.0.1:${PORT}:8080"
  db:
    image: postgres:16
  replica:
    image: postgres:16
"""
    )
    graph = diagnose(tmp_path).dependency_map
    nodes = {node.id: node for node in graph.nodes}
    edges = {(edge.source, edge.target, edge.confidence) for edge in graph.edges}
    assert "port:tcp:18080" in nodes
    assert "port:udp:1053" in nodes
    assert "service:api:port:tcp:8080" in nodes
    assert nodes["port:tcp:18080"].state == "unknown"
    assert ("service:api", "service:db", "verified") in edges
    assert not any(
        edge.confidence == "inferred" and edge.target.endswith("db")
        for edge in graph.edges
    )
    assert ("project", "data-hint:redis", "inferred") in edges
    assert nodes["data-hint:redis"].state == "unknown"


@pytest.mark.parametrize(
    "yaml_text",
    ["services: [", "services:\n  api: {}\n  api: {}\n", "services: [api]"],
)
def test_invalid_compose_yields_a_traceable_warning(
    tmp_path: Path, yaml_text: str
) -> None:
    (tmp_path / "repodoctor.toml").write_text("docker = false")
    (tmp_path / "compose.yaml").write_text(yaml_text)
    report = diagnose(tmp_path)

    findings = [
        finding for finding in report.findings if finding.code == "invalid-compose"
    ]
    assert len(findings) == 1
    assert findings[0].path == "compose.yaml"
    assert not report.dependency_map.nodes
    check = next(check for check in report.checks if check.id == "dependency-map")
    assert check.finding_indexes == (report.findings.index(findings[0]),)


def test_service_limit_keeps_edges_referentially_valid(tmp_path: Path) -> None:
    (tmp_path / "repodoctor.toml").write_text("docker = false")
    services = "".join(
        f"  demo-{index}:\n    depends_on: [demo-59]\n" for index in range(60)
    )
    (tmp_path / "compose.yaml").write_text("services:\n" + services)
    graph = diagnose(tmp_path).dependency_map

    assert graph.truncated
    identities = {node.id for node in graph.nodes}
    assert len([node for node in graph.nodes if node.kind == "service"]) == 48
    assert all(
        edge.source in identities and edge.target in identities for edge in graph.edges
    )
