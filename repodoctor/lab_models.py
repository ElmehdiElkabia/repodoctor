"""Report types for RepoDoctor Labs experiments (Feature 15).

Experiment results live in their own report section. They are never added to
``Report.findings`` or ``Report.checks``, so enabling an experiment cannot
change exit codes, check statuses, pull request comparisons, health cards,
history, or editor diagnostics.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from .models import Finding

LabStatus = Literal["passed", "warning", "failed", "skipped"]


@dataclass(frozen=True)
class ExperimentResult:
    id: str
    title: str
    status: LabStatus
    findings: tuple[Finding, ...] = ()
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "findings": [asdict(finding) for finding in self.findings],
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class LabsReport:
    enabled: tuple[str, ...] = ()
    experiments: tuple[ExperimentResult, ...] = ()
    notices: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": list(self.enabled),
            "experiments": [result.to_dict() for result in self.experiments],
            "notices": list(self.notices),
        }
