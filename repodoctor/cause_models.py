"""Root-cause hypotheses and references to their supporting report evidence."""

from dataclasses import dataclass
from typing import Any, Literal

from .graph_models import Confidence

Observation = Literal["confirmed_failure", "warning"]


@dataclass(frozen=True)
class PotentialImpact:
    component_id: str
    edge_ids: tuple[str, ...]
    confidence: Confidence

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "edge_ids": list(self.edge_ids),
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class RootCause:
    id: str
    rule: str
    title: str
    observation: Observation
    explanation: str
    finding_indexes: tuple[int, ...]
    origin_component_ids: tuple[str, ...]
    affected: tuple[PotentialImpact, ...]
    next_steps: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "rule": self.rule,
            "title": self.title,
            "observation": self.observation,
            "explanation": self.explanation,
            "finding_indexes": list(self.finding_indexes),
            "origin_component_ids": list(self.origin_component_ids),
            "affected": [impact.to_dict() for impact in self.affected],
            "next_steps": list(self.next_steps),
        }


@dataclass(frozen=True)
class RootCauseAnalysis:
    hypotheses: tuple[RootCause, ...] = ()
    truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "hypotheses": [cause.to_dict() for cause in self.hypotheses],
            "truncated": self.truncated,
        }
