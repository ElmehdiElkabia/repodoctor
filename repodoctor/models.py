"""Shared report types for the engine, CLI, and API."""

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

Severity = Literal["error", "warning"]
ProjectKind = Literal["python", "node"]
CheckStatus = Literal["passed", "failed", "warning"]


@dataclass(frozen=True)
class Finding:
    severity: Severity
    code: str
    message: str
    path: str
    line: int | None = None
    recommendation: str = ""


@dataclass(frozen=True)
class CheckResult:
    id: str
    title: str
    status: CheckStatus
    finding_indexes: tuple[int, ...]


@dataclass(frozen=True, order=True)
class Dependency:
    prerequisite: str
    dependent: str


@dataclass(frozen=True)
class Hypothesis:
    check_id: str
    observation: Literal["failed", "warning"]
    explanation: str
    affected_check_ids: tuple[str, ...]
    evidence_indexes: tuple[int, ...]
    next_steps: tuple[str, ...]


@dataclass(frozen=True)
class RootCauseAnalysis:
    dependencies: tuple[Dependency, ...] = ()
    hypotheses: tuple[Hypothesis, ...] = ()


@dataclass(frozen=True)
class Report:
    root: Path
    files_checked: int
    findings: tuple[Finding, ...]
    projects: tuple[ProjectKind, ...] = ()
    checks: tuple[CheckResult, ...] = ()

    root_cause_analysis: RootCauseAnalysis = RootCauseAnalysis()

    @property
    def has_errors(self) -> bool:
        return any(finding.severity == "error" for finding in self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": str(self.root),
            "projects": list(self.projects),
            "files_checked": self.files_checked,
            "findings": [asdict(finding) for finding in self.findings],
            "root_cause_analysis": {
                "dependencies": [
                    asdict(edge) for edge in self.root_cause_analysis.dependencies
                ],
                "hypotheses": [
                    {
                        **asdict(item),
                        "affected_check_ids": list(item.affected_check_ids),
                        "evidence_indexes": list(item.evidence_indexes),
                        "next_steps": list(item.next_steps),
                    }
                    for item in self.root_cause_analysis.hypotheses
                ],
            },
            "checks": [
                {**asdict(check), "finding_indexes": list(check.finding_indexes)}
                for check in self.checks
            ],
        }
