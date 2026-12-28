"""Onboarding guide steps shared by the engine, CLI, API, and MCP server."""

from dataclasses import dataclass
from typing import Any, Literal

Phase = Literal[
    "runtime", "dependencies", "configuration", "services", "verification", "follow_up"
]
StepStatus = Literal["done", "action", "review"]

PHASES: dict[Phase, str] = {
    "runtime": "Runtimes",
    "dependencies": "Dependencies",
    "configuration": "Configuration",
    "services": "Services",
    "verification": "Verification",
    "follow_up": "Follow-up",
}


@dataclass(frozen=True)
class Step:
    id: str
    phase: Phase
    title: str
    status: StepStatus
    detail: str
    commands: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()
    finding_indexes: tuple[int, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "phase": self.phase,
            "title": self.title,
            "status": self.status,
            "detail": self.detail,
            "commands": list(self.commands),
            "sources": list(self.sources),
            "finding_indexes": list(self.finding_indexes),
        }


@dataclass(frozen=True)
class OnboardingGuide:
    steps: tuple[Step, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"steps": [step.to_dict() for step in self.steps]}
