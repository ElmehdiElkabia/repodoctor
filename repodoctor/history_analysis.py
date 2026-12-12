"""Describe health and categorized drift using only recorded observations."""

from dataclasses import dataclass
from typing import Literal

from .snapshot_diff import ComparisonRow, compare
from .snapshot_models import Snapshot

Health = Literal["healthy", "failed", "unverified"]
_DRIFT_CATEGORIES = {
    "Runtime": "Runtime",
    "Dependency": "Dependency",
    "Service": "Service",
    "TCP port": "Configuration",
    "Environment variable": "Configuration",
    "Platform": "Platform",
}


@dataclass(frozen=True)
class Transition:
    baseline: Health
    candidate: Health
    drift: tuple[str, ...]
    rows: tuple[ComparisonRow, ...]

    @property
    def regression(self) -> bool:
        return self.baseline == "healthy" and self.candidate == "failed"


def health(snapshot: Snapshot) -> Health:
    statuses = [
        *(item.status for item in snapshot.runtimes.values()),
        *(item.status for item in snapshot.dependencies.values()),
        *snapshot.services.values(),
        *snapshot.ports.values(),
        *snapshot.environment.values(),
    ]
    if {
        "missing",
        "incompatible",
        "unavailable",
        "occupied",
        "not-listening",
    }.intersection(statuses):
        return "failed"
    if not statuses or "unknown" in statuses:
        return "unverified"
    return "healthy"


def analyze_transition(baseline: Snapshot, candidate: Snapshot) -> Transition:
    rows = tuple(row for row in compare(baseline, candidate) if row.relevance != "same")
    return Transition(
        health(baseline),
        health(candidate),
        tuple(sorted({_DRIFT_CATEGORIES[row.category] for row in rows})),
        rows,
    )
