"""Build reviewable repairs from verified diagnostics and bounded TOML inputs."""

import os
import re
import tomllib
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal

from .models import Report
from .project import read_file

CONFIG_FILES = ("repodoctor.toml", "pyproject.toml")
APPLY_COMMAND = "repodoctor fix --interactive"
_ASSIGNMENT = re.compile(
    r"^[ \t]*(?P<key>ports|docker)[ \t]*=(?P<value>[^\r\n]*)",
    re.MULTILINE,
)
_FINDING_SETTINGS = {"invalid-ports": "ports", "invalid-docker-setting": "docker"}


@dataclass(frozen=True)
class Change:
    line: int
    before: str
    after: str


@dataclass(frozen=True)
class RepairAction:
    path: str
    purpose: str
    risk: Literal["low", "requires-review"]
    prerequisites: tuple[str, ...]
    finding_indexes: tuple[int, ...]
    command: str | None = None
    changes: tuple[Change, ...] = ()


@dataclass(frozen=True)
class PreparedEdit:
    action: RepairAction
    original: bytes
    replacement: bytes

    @property
    def fingerprint(self) -> str:
        return sha256(self.original).hexdigest()


def _settings(document: dict[str, Any], filename: str) -> dict[str, Any]:
    settings = document
    if filename == "pyproject.toml":
        for key in ("tool", "repodoctor"):
            value = settings.get(key)
            if not isinstance(value, dict):
                return {}
            settings = value
    return settings


def _normalized(key: str, value: Any) -> str | None:
    if key == "docker":
        return value if isinstance(value, str) and value in {"true", "false"} else None
    if (
        not isinstance(value, list)
        or not 1 <= len(value) <= 32
        or not any(isinstance(item, str) for item in value)
    ):
        return None
    ports: list[int] = []
    for item in value:
        if isinstance(item, str) and re.fullmatch(r"[0-9]{1,5}", item):
            item = int(item)
        if type(item) is not int or not 1 <= item <= 65535:
            return None
        ports.append(item)
    return "[" + ", ".join(map(str, ports)) + "]"


def prepare_edit(report: Report) -> PreparedEdit | None:
    if os.name != "posix":
        return None
    for filename in CONFIG_FILES:
        indexes = {
            _FINDING_SETTINGS[finding.code]: index
            for index, finding in enumerate(report.findings)
            if finding.severity == "error"
            and finding.path == filename
            and finding.code in _FINDING_SETTINGS
        }
        if indexes:
            return _prepare_file(report.root, filename, indexes)
    return None


def _prepare_file(
    root: Path, filename: str, indexes: dict[str, int]
) -> PreparedEdit | None:
    try:
        original = read_file(root / filename)
        source = original.decode("utf-8")
        parsed = tomllib.loads(source)
        settings = _settings(parsed, filename)
        edits = []
        for key, index in indexes.items():
            matches = [
                match for match in _ASSIGNMENT.finditer(source) if match["key"] == key
            ]
            if len(matches) != 1:
                continue
            match = matches[0]
            # Parse the candidate token independently before considering it for display.
            raw_value = match["value"].partition("#")[0]
            left_trimmed = raw_value.lstrip(" \t")
            before = left_trimmed.rstrip(" \t")
            if len(before) > 1024:
                continue
            try:
                value = tomllib.loads(f"{key} = {before}")[key]
            except ValueError:
                continue
            if key not in settings or value != settings[key]:
                continue
            after = _normalized(key, value)
            if after is None:
                continue
            start = match.start("value") + len(raw_value) - len(left_trimmed)
            end = start + len(before)
            change = Change(
                source.count("\n", 0, start) + 1,
                f"{key} = {before}",
                f"{key} = {after}",
            )
            edits.append((start, end, after, index, change))
            settings[key] = tomllib.loads(f"{key} = {after}")[key]

        if not edits:
            return None
        replacement = source
        for start, end, after, _, _ in sorted(edits, reverse=True):
            replacement = replacement[:start] + after + replacement[end:]
        if tomllib.loads(replacement) != parsed:
            return None
    except (OSError, ValueError, KeyError, RecursionError):
        return None

    ordered = sorted(edits)
    action = RepairAction(
        filename,
        "Convert quoted configuration values to the TOML types required by RepoDoctor.",
        "low",
        (
            "Run from the scanned repository root.",
            "The configuration file must match this preview.",
            "The repository and private backup location must be writable.",
        ),
        tuple(item[3] for item in ordered),
        APPLY_COMMAND,
        tuple(item[4] for item in ordered),
    )
    return PreparedEdit(action, original, replacement.encode("utf-8"))


def build_plan(report: Report, edit: PreparedEdit | None) -> tuple[RepairAction, ...]:
    covered = set(edit.action.finding_indexes) if edit else set()
    ranked = (
        index
        for hypothesis in report.root_cause_analysis.hypotheses
        for index in hypothesis.evidence_indexes
    )
    order = dict.fromkeys((*ranked, *range(len(report.findings))))
    manual = tuple(
        RepairAction(
            report.findings[index].path,
            report.findings[index].recommendation,
            "requires-review",
            ("Verify the finding and review the project's setup instructions.",),
            (index,),
        )
        for index in order
        if index not in covered and report.findings[index].recommendation
    )
    return (edit.action, *manual) if edit else manual
