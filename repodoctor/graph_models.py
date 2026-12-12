"""Repository components, relationships, and their scan evidence."""

from dataclasses import asdict, dataclass
from typing import Any, Literal

ComponentKind = Literal[
    "project", "frontend", "backend", "docker", "service", "database", "cache", "port"
]
ComponentState = Literal["healthy", "warning", "failed", "unknown"]
Confidence = Literal["verified", "inferred"]
Relationship = Literal["association", "dependency", "docker_host", "port_binding"]


@dataclass(frozen=True)
class Evidence:
    path: str
    description: str


@dataclass(frozen=True)
class GraphNode:
    id: str
    label: str
    kind: ComponentKind
    evidence: Evidence
    technology: str | None = None
    state: ComponentState = "unknown"
    check_ids: tuple[str, ...] = ()
    finding_indexes: tuple[int, ...] = ()


@dataclass(frozen=True)
class GraphEdge:
    id: str
    source: str
    target: str
    label: str
    confidence: Confidence
    evidence: Evidence
    relationship: Relationship = "association"


@dataclass(frozen=True)
class DependencyMap:
    nodes: tuple[GraphNode, ...] = ()
    edges: tuple[GraphEdge, ...] = ()
    truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": [
                {
                    **asdict(node),
                    "check_ids": list(node.check_ids),
                    "finding_indexes": list(node.finding_indexes),
                }
                for node in self.nodes
            ],
            "edges": [asdict(edge) for edge in self.edges],
            "truncated": self.truncated,
        }
