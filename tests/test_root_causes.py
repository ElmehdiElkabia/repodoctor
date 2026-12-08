import json
import socket
from pathlib import Path

from repodoctor import diagnose
from repodoctor.graph_models import (
    ComponentKind,
    Confidence,
    DependencyMap,
    Evidence,
    GraphEdge,
    GraphNode,
    Relationship,
)
from repodoctor.models import Finding
from repodoctor.root_causes import analyze

_SOURCE = Evidence("compose.yaml", "Sourced from a Compose declaration.")


def component(name: str, kind: ComponentKind, *indexes: int) -> GraphNode:
    return GraphNode(name, name, kind, _SOURCE, finding_indexes=indexes)


def edge(
    dependent: str,
    prerequisite: str,
    confidence: Confidence = "verified",
    relationship: Relationship = "dependency",
) -> GraphEdge:
    return GraphEdge(
        f"{dependent}>{prerequisite}:{confidence}",
        dependent,
        prerequisite,
        "Depends on",
        confidence,
        _SOURCE,
        relationship,
    )


def test_database_failure_ranks_ahead_of_potential_downstream_symptoms() -> None:
    findings = [
        Finding("error", "frontend-api-failed", "Frontend API request failed", "."),
        Finding(
            "error",
            "backend-connection-failed",
            "Backend database connection failed",
            ".",
        ),
        Finding(
            "error",
            "service-unavailable",
            "PostgreSQL unavailable",
            ".",
            recommendation="Check the database service connection.",
        ),
    ]
    edges = (edge("backend", "postgres"), edge("frontend", "backend"))
    graph = DependencyMap(
        (
            component("frontend", "frontend", 0),
            component("backend", "backend", 1),
            component("postgres", "database", 2),
        ),
        edges,
    )

    analysis = analyze(findings, graph)

    leading, middle, last = analysis.hypotheses
    assert leading.title == "PostgreSQL unavailable"
    assert leading.observation == "confirmed_failure"
    assert leading.finding_indexes == (2,)
    assert leading.origin_component_ids == ("postgres",)
    assert [impact.component_id for impact in leading.affected] == [
        "backend",
        "frontend",
    ]
    assert leading.affected[-1].edge_ids == tuple(item.id for item in edges)
    assert leading.affected[-1].confidence == "verified"
    assert leading.next_steps == ("Check the database service connection.",)
    assert middle.finding_indexes == (1,)
    assert last.finding_indexes == (0,)
    assert (
        analyze(
            findings,
            DependencyMap(tuple(reversed(graph.nodes)), tuple(reversed(edges))),
        )
        == analysis
    )


def test_independent_port_failures_keep_separate_evidence_and_paths() -> None:
    findings = [
        Finding("error", "port-occupied", "Port 7000 is occupied", "."),
        Finding("error", "port-occupied", "Port 8000 is occupied", "."),
        Finding(
            "error",
            "missing-env",
            "A required environment variable is missing",
            ".env.example",
        ),
    ]
    graph = DependencyMap(
        (
            component("port:7000", "port", 0),
            component("port:8000", "port", 1),
            component("api", "service"),
            component("worker", "service"),
        ),
        (
            edge("api", "port:7000", relationship="port_binding"),
            edge("worker", "port:8000", relationship="port_binding"),
        ),
    )

    left, right, env = analyze(findings, graph).hypotheses

    assert left.finding_indexes == (0,)
    assert right.finding_indexes == (1,)
    assert [item.component_id for item in left.affected] == ["api"]
    assert [item.component_id for item in right.affected] == ["worker"]
    assert env.finding_indexes == (2,)
    assert not env.affected


def test_cycle_ignores_associations_and_prefers_declared_path_over_inferred_shortcut() -> (
    None
):
    findings = [Finding("error", "service-unavailable", "Database unavailable", ".")]
    declared = (edge("api", "db"), edge("web", "api"))
    graph = DependencyMap(
        (
            component("db", "database", 0),
            component("api", "backend"),
            component("web", "frontend"),
            component("project", "project"),
            component("worker", "service"),
        ),
        (
            *declared,
            edge("db", "api"),
            edge("web", "db", "inferred"),
            edge("worker", "api", "inferred"),
            edge("project", "db", relationship="association"),
        ),
    )

    (cause,) = analyze(findings, graph).hypotheses

    impacts = {impact.component_id: impact for impact in cause.affected}
    assert set(impacts) == {"api", "web", "worker"}
    assert impacts["web"].confidence == "verified"
    assert impacts["web"].edge_ids == tuple(item.id for item in declared)
    assert impacts["worker"].confidence == "inferred"


def test_unverified_port_is_not_used_as_a_cascade_origin() -> None:
    finding = Finding("warning", "port-unavailable", "Could not check port", ".")
    graph = DependencyMap(
        (component("port", "port", 0), component("db", "database")),
        (edge("db", "port", relationship="port_binding"),),
    )
    (cause,) = analyze([finding], graph).hypotheses

    assert cause.observation == "warning"
    assert cause.finding_indexes == (0,)
    assert cause.origin_component_ids == ("port",)
    assert not cause.affected


def test_shared_runtime_check_yields_one_hypothesis() -> None:
    findings = [
        Finding("error", "node-version", "Node version is incompatible", "package.json")
    ]
    graph = DependencyMap(
        (
            component("react", "frontend", 0),
            component("next", "frontend", 0),
        )
    )

    (cause,) = analyze(findings, graph).hypotheses

    assert cause.finding_indexes == (0,)
    assert cause.origin_component_ids == ("next", "react")


def test_real_port_conflict_reaches_db_api_and_web_in_scan_json(tmp_path: Path) -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        (tmp_path / "repodoctor.toml").write_text(f"ports = [{port}]\ndocker = false\n")
        (tmp_path / "compose.yaml").write_text(
            f"""services:
  web:
    depends_on: [api]
  api:
    depends_on: [db]
  db:
    image: postgres:16
    ports: ["127.0.0.1:{port}:5432"]
"""
        )
        result = json.loads(json.dumps(diagnose(tmp_path).to_dict()))

    (cause,) = result["root_causes"]["hypotheses"]
    assert cause["origin_component_ids"] == [f"port:tcp:{port}"]
    assert cause["next_steps"][0].startswith("Identify the listener")
    assert result["findings"][cause["finding_indexes"][0]]["code"] == "port-occupied"
    assert [impact["component_id"] for impact in cause["affected"]] == [
        "service:db",
        "service:api",
        "service:web",
    ]
    assert len(cause["affected"][2]["edge_ids"]) == 3
    nodes = {node["id"]: node for node in result["dependency_map"]["nodes"]}
    assert nodes["service:db"]["state"] == "unknown"
