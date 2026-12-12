"""Rank diagnostic hypotheses using observed results and declared dependencies."""

from collections import defaultdict
from collections.abc import Iterable, Sequence

from .models import CheckResult, Dependency, Finding, Hypothesis, RootCauseAnalysis


def analyze(
    checks: Sequence[CheckResult],
    findings: Sequence[Finding],
    dependencies: Iterable[Dependency],
) -> RootCauseAnalysis:
    by_id = {check.id: check for check in checks}
    edges = tuple(
        sorted(
            {
                edge
                for edge in dependencies
                if edge.prerequisite in by_id and edge.dependent in by_id
            }
        )
    )
    failed = {check.id for check in checks if check.status == "failed"}
    downstream: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        if edge.prerequisite in failed and edge.dependent in failed:
            downstream[edge.prerequisite].add(edge.dependent)

    reach: dict[str, set[str]] = {}
    for check_id in failed:
        visited = {check_id}
        pending = [check_id]
        while pending:
            for dependent in downstream.get(pending.pop(), ()):
                if dependent not in visited:
                    visited.add(dependent)
                    pending.append(dependent)
        reach[check_id] = visited - {check_id}

    has_upstream_failure = {
        dependent
        for check_id, affected in reach.items()
        for dependent in affected
        if check_id not in reach[dependent]
    }
    hypotheses = []
    for check in checks:
        if check.status == "passed" or check.id in has_upstream_failure:
            continue
        affected_ids = tuple(sorted(reach.get(check.id, ())))
        if check.status == "warning":
            explanation = "This check raised a warning. Its impact needs verification."
        elif check.id in downstream.get(check.id, ()) or any(
            check.id in reach[dependent] for dependent in affected_ids
        ):
            explanation = (
                "This failed check participates in a dependency cycle. The results "
                "cannot establish where the failure began."
            )
        elif affected_ids:
            explanation = (
                "Declared dependencies link this failed check to the other failed checks. "
                "That makes a cascade plausible. The cause still needs verification."
            )
        else:
            explanation = (
                "This check failed with no upstream failure linked by a continuous "
                "chain of failed checks."
            )

        evidence = tuple(
            index
            for check_id in (check.id, *affected_ids)
            for index in by_id[check_id].finding_indexes
        )
        steps = tuple(
            dict.fromkeys(
                findings[index].recommendation
                for index in check.finding_indexes
                if findings[index].recommendation
            )
        )
        if affected_ids:
            steps = (
                *steps,
                "Rescan after addressing the suspected causes to see which failures persist.",
            )
        hypotheses.append(
            Hypothesis(
                check.id, check.status, explanation, affected_ids, evidence, steps
            )
        )
    hypotheses.sort(
        key=lambda item: (
            item.observation != "failed",
            -len(item.affected_check_ids),
            item.check_id,
        )
    )
    return RootCauseAnalysis(edges, tuple(hypotheses))
