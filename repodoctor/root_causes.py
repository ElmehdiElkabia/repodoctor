"""Rank local startup blockers and trace their possible effects through the map."""

from collections import defaultdict, deque
from collections.abc import Sequence
from dataclasses import dataclass

from .cause_models import Observation, PotentialImpact, RootCause, RootCauseAnalysis
from .graph_models import Confidence, DependencyMap, GraphEdge
from .models import Finding

_MAX_HYPOTHESES = 40
# Security findings matter, but they do not explain why a project fails to start.
_INFORMATIONAL_CODES = {
    "no-python-files",
    "missing-metadata",
    "exposed-secret",
    "tracked-secret-file",
    "exposed-data-service",
    "git-index-unverified",
    "security-scan-limited",
}


@dataclass(frozen=True)
class _Rule:
    id: str
    title: str | None
    explanation: str
    group: bool = False
    next_step: str | None = None


_RUNTIME = _Rule(
    "runtime",
    "Runtime prerequisite",
    "The observed runtime problem can prevent this project from starting with the declared interpreter.",
    group=True,
)
_DEPENDENCIES = _Rule(
    "packages",
    "Required packages need attention",
    "Missing or incompatible direct dependencies can prevent applications from loading in this environment.",
    group=True,
)
_RULES = {
    "docker-missing": _Rule(
        "docker",
        None,
        "Compose services require a working local Docker installation for this startup path.",
    ),
    "docker-unavailable": _Rule(
        "docker",
        None,
        "The default local daemon did not respond to the scan. Compose services that depend on it may be unable to start or be managed.",
    ),
    "port-occupied": _Rule(
        "port-binding",
        None,
        "The bind check found an occupied port. A service configured to publish it may be blocked by another listener.",
        next_step="Identify the listener and check whether it belongs to the expected service. For a conflicting listener, free the port or choose a different host port.",
    ),
    "missing-env": _Rule(
        "environment",
        None,
        "A required name from the environment template was absent. Review which startup command or service consumes it.",
    ),
    "node-unavailable": _RUNTIME,
    "node-version": _RUNTIME,
    "python-version": _RUNTIME,
    "missing-node-dependency": _DEPENDENCIES,
    "missing-python-dependency": _DEPENDENCIES,
    "python-dependency-version": _DEPENDENCIES,
    "python-syntax": _Rule(
        "source-syntax",
        None,
        "The active interpreter could not compile this file. Code paths that load it may fail to start.",
    ),
}
_OTHER = _Rule(
    "observed-failure",
    None,
    "The scan recorded this failure. Review the finding and any dependency paths before attributing other failures to it.",
)
_WARNING = _Rule(
    "unverified-check",
    None,
    "The scan found an issue or could not fully verify this check. Resolve the warning before using it to attribute downstream failures.",
)


def _impact_links(graph: DependencyMap) -> dict[str, list[tuple[str, GraphEdge]]]:
    links: dict[str, list[tuple[str, GraphEdge]]] = defaultdict(list)
    nodes = {node.id for node in graph.nodes}
    for edge in sorted(graph.edges, key=lambda edge: edge.id):
        if edge.source not in nodes or edge.target not in nodes:
            continue
        if edge.relationship == "docker_host":
            links[edge.source].append((edge.target, edge))
        elif edge.relationship in ("dependency", "port_binding"):
            links[edge.target].append((edge.source, edge))
    return links


def _paths(
    origin: tuple[str, ...],
    links: dict[str, list[tuple[str, GraphEdge]]],
    *,
    allow_inferred: bool,
) -> dict[str, tuple[str, ...]]:
    paths: dict[str, tuple[str, ...]] = dict.fromkeys(origin, ())
    pending = deque(origin)
    while pending:
        current = pending.popleft()
        for target, edge in links.get(current, ()):
            if target in paths or (
                edge.confidence == "inferred" and not allow_inferred
            ):
                continue
            paths[target] = (*paths[current], edge.id)
            pending.append(target)
    for component in origin:
        del paths[component]
    return paths


def _affected(
    origin: tuple[str, ...], links: dict[str, list[tuple[str, GraphEdge]]]
) -> tuple[PotentialImpact, ...]:
    declared = _paths(origin, links, allow_inferred=False)
    reachable = _paths(origin, links, allow_inferred=True)

    def order(component: str) -> tuple[bool, int, str]:
        return (
            component not in declared,
            len(declared.get(component, reachable[component])),
            component,
        )

    results = []
    for component in sorted(reachable, key=order):
        confidence: Confidence = "verified" if component in declared else "inferred"
        results.append(
            PotentialImpact(
                component,
                declared.get(component, reachable[component]),
                confidence,
            )
        )
    return tuple(results)


def analyze(findings: Sequence[Finding], graph: DependencyMap) -> RootCauseAnalysis:
    """Rank observed blockers without treating downstream effects as observations."""
    owners: dict[int, list[str]] = defaultdict(list)
    for node in sorted(graph.nodes, key=lambda node: node.id):
        for index in set(node.finding_indexes):
            owners[index].append(node.id)

    groups: dict[tuple[_Rule, tuple[str, ...], int | str], list[int]] = defaultdict(
        list
    )
    for index, finding in enumerate(findings):
        if finding.code in _INFORMATIONAL_CODES:
            continue
        rule = (
            _WARNING
            if finding.severity == "warning"
            else _RULES.get(finding.code, _OTHER)
        )
        # A report scans one environment per language. Keep each port and
        # each independent configuration failure separate.
        scope: int | str = finding.code if rule.group else index
        groups[rule, tuple(owners.get(index, ())), scope].append(index)

    links = _impact_links(graph)
    impacts_by_origin: dict[tuple[str, ...], tuple[PotentialImpact, ...]] = {}
    hypotheses = []
    for (rule, origin, _), indexes in groups.items():
        first = indexes[0]
        finding = findings[first]
        observation: Observation = (
            "confirmed_failure" if finding.severity == "error" else "warning"
        )
        impact: tuple[PotentialImpact, ...] = ()
        if observation == "confirmed_failure" and origin:
            if origin not in impacts_by_origin:
                impacts_by_origin[origin] = _affected(origin, links)
            impact = impacts_by_origin[origin]
        explanation = rule.explanation
        if impact:
            explanation += " The map shows paths to components that could be affected if this blocker prevents startup."
        hypotheses.append(
            RootCause(
                id=f"{rule.id}:{first}",
                rule=rule.id,
                title=rule.title or finding.message,
                observation=observation,
                explanation=explanation,
                finding_indexes=tuple(indexes),
                origin_component_ids=origin,
                affected=impact,
                next_steps=(rule.next_step,)
                if rule.next_step
                else tuple(
                    dict.fromkeys(
                        findings[index].recommendation
                        for index in indexes
                        if findings[index].recommendation
                    )
                ),
            )
        )

    def rank(cause: RootCause) -> tuple[bool, int, int, int]:
        declared = sum(impact.confidence == "verified" for impact in cause.affected)
        return (
            cause.observation != "confirmed_failure",
            -declared,
            -len(cause.affected),
            cause.finding_indexes[0],
        )

    hypotheses.sort(key=rank)
    return RootCauseAnalysis(
        tuple(hypotheses[:_MAX_HYPOTHESES]),
        graph.truncated or len(hypotheses) > _MAX_HYPOTHESES,
    )
