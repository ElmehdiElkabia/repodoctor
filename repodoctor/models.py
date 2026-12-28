"""Shared report types for the engine, CLI, and API."""

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from .cause_models import RootCauseAnalysis
from .graph_models import DependencyMap
from .lab_models import LabsReport
from .onboarding_models import OnboardingGuide

Severity = Literal["error", "warning"]
ProjectKind = Literal["python", "node"]
CheckStatus = Literal["passed", "failed", "warning"]


def _json_path(path: str) -> str:
    # Unix filenames may contain bytes that cannot be represented as UTF-8.
    return path.encode("utf-8", errors="backslashreplace").decode("utf-8")


@dataclass(frozen=True)
class Finding:
    severity: Severity
    code: str
    message: str
    path: str
    line: int | None = None
    recommendation: str = ""


def finding_key(finding: Finding) -> tuple[str, str, str, str]:
    """Identify a finding across scans.

    Line numbers are left out so edits above a finding do not report it as
    resolved and reintroduced.
    """
    return (finding.severity, finding.code, finding.path, finding.message)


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
    dependency_map: DependencyMap = field(default_factory=DependencyMap)
    root_causes: RootCauseAnalysis = field(default_factory=RootCauseAnalysis)
    onboarding: OnboardingGuide = field(default_factory=OnboardingGuide)
    # Experimental results. Never counted in findings, checks, or has_errors.
    labs: LabsReport = field(default_factory=LabsReport)

    @property
    def has_errors(self) -> bool:
        return any(finding.severity == "error" for finding in self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": _json_path(str(self.root)),
            "dependency_map": self.dependency_map.to_dict(),
            "root_causes": self.root_causes.to_dict(),
            "onboarding": self.onboarding.to_dict(),
            "projects": list(self.projects),
            "files_checked": self.files_checked,
            "findings": [
                {**asdict(finding), "path": _json_path(finding.path)}
                for finding in self.findings
            ],
            "checks": [
                {**asdict(check), "finding_indexes": list(check.finding_indexes)}
                for check in self.checks
            ],
            "labs": self.labs.to_dict(),
        }
