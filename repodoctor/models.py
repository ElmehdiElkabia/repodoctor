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


@dataclass(frozen=True)
class Report:
    root: Path
    files_checked: int
    findings: tuple[Finding, ...]
    projects: tuple[ProjectKind, ...] = ()
    checks: tuple[CheckResult, ...] = ()

    @property
    def has_errors(self) -> bool:
        return any(finding.severity == "error" for finding in self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": str(self.root),
            "projects": list(self.projects),
            "files_checked": self.files_checked,
            "findings": [asdict(finding) for finding in self.findings],
            "checks": [
                {**asdict(check), "finding_indexes": list(check.finding_indexes)}
                for check in self.checks
            ],
        }
