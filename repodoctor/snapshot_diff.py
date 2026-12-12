"""Compare like-for-like snapshot observations and explain potential impact."""

from dataclasses import dataclass
from typing import Literal

from packaging.version import Version

from .snapshot_models import Snapshot, VersionObservation

Relevance = Literal["impact", "review", "context", "same"]
Observation = VersionObservation | str | None
_BLOCKED = {"missing", "incompatible", "unavailable", "not-listening", "occupied"}
_READY = {"available", "present", "free", "listening"}
_ACTIONS = {
    "Runtime": "Use a runtime that satisfies the project's version requirements.",
    "Dependency": "Check the lockfile and align the direct dependency in the active environment.",
    "Service": "Verify the expected service and its local endpoint using the project's setup guide.",
    "TCP port": "Check which application owns the port and compare the intended local port configuration.",
    "Environment variable": "Check how the required name is supplied on both machines.",
}


@dataclass(frozen=True)
class ComparisonRow:
    category: str
    name: str
    baseline: str
    candidate: str
    relevance: Relevance
    explanation: str
    action: str | None = None


def _display(value: Observation) -> str:
    if isinstance(value, VersionObservation):
        return f"{value.version} ({value.status})" if value.version else value.status
    return value if value is not None else "Not recorded"


def _status(value: Observation) -> str | None:
    return value.status if isinstance(value, VersionObservation) else value


def _equal(name: str, left: Observation, right: Observation) -> bool:
    if left == right:
        return True
    return (
        name.split(":")[0] == "python"
        and isinstance(left, VersionObservation)
        and isinstance(right, VersionObservation)
        and left.status == right.status
        and left.version is not None
        and right.version is not None
        and Version(left.version) == Version(right.version)
    )


def _compare(
    category: str, name: str, left: Observation, right: Observation
) -> ComparisonRow:
    a, b = _status(left), _status(right)
    relevance: Relevance
    action = None
    if _equal(name, left, right):
        relevance, explanation = "same", "The recorded observations agree."
    elif category == "Platform":
        relevance, explanation = (
            "context",
            "Platform differences are expected across machines and can affect native tooling.",
        )
    elif a is None or b is None:
        relevance, explanation = (
            "review",
            "Only one snapshot recorded this item. Declarations, platform conditions, or probe coverage may differ.",
        )
        action = "Compare the project checkout and declarations, then capture both snapshots again."
    elif a == "unknown" or b == "unknown":
        relevance, explanation = (
            "review",
            "At least one snapshot could not verify the observation.",
        )
        action = _ACTIONS[category]
    elif (a in _BLOCKED and b in _READY) or (b in _BLOCKED and a in _READY):
        relevance, explanation = (
            "impact",
            "A prerequisite or expected local resource was blocked on one machine and available on the other.",
        )
        action = _ACTIONS[category]
    elif a == b == "available":
        relevance, explanation = (
            "review",
            "The observed versions differ while both are available. Version drift alone does not establish a failure.",
        )
        action = _ACTIONS[category]
    else:
        relevance, explanation = (
            "review",
            "The observations differ and both machines may need investigation.",
        )
        action = _ACTIONS[category]
    return ComparisonRow(
        category, name, _display(left), _display(right), relevance, explanation, action
    )


def compare(baseline: Snapshot, candidate: Snapshot) -> tuple[ComparisonRow, ...]:
    rows = [
        _compare(
            "Platform", "Operating system", baseline.platform.os, candidate.platform.os
        ),
        _compare(
            "Platform",
            "Architecture",
            baseline.platform.architecture,
            candidate.platform.architecture,
        ),
    ]
    for category, before, after in (
        ("Runtime", baseline.runtimes, candidate.runtimes),
        ("Dependency", baseline.dependencies, candidate.dependencies),
        ("Service", baseline.services, candidate.services),
        ("TCP port", baseline.ports, candidate.ports),
        ("Environment variable", baseline.environment, candidate.environment),
    ):
        for name in sorted(before.keys() | after.keys()):
            rows.append(_compare(category, name, before.get(name), after.get(name)))
    level = {"impact": 0, "review": 1, "context": 2, "same": 3}
    return tuple(
        sorted(rows, key=lambda row: (level[row.relevance], row.category, row.name))
    )
