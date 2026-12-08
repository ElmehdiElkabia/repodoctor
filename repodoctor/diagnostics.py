"""Inspect project metadata and Python syntax without executing project code."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Severity = Literal["error", "warning"]

_EXCLUDED_DIRECTORIES = {
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}


@dataclass(frozen=True)
class Finding:
    severity: Severity
    code: str
    message: str
    path: str
    line: int | None = None


@dataclass(frozen=True)
class Report:
    root: Path
    files_checked: int
    findings: tuple[Finding, ...]

    @property
    def has_errors(self) -> bool:
        return any(finding.severity == "error" for finding in self.findings)


def diagnose(path: str | Path = ".") -> Report:
    """Return findings for a project directory using the running Python version."""
    root = Path(path).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    findings = _check_metadata(root)
    files_checked = 0

    def record_walk_error(error: OSError) -> None:
        location = (
            Path(error.filename).relative_to(root) if error.filename else Path(".")
        )
        findings.append(
            Finding("error", "directory-read", str(error), location.as_posix())
        )

    for directory, subdirectories, filenames in os.walk(
        root, onerror=record_walk_error
    ):
        subdirectories[:] = sorted(
            name
            for name in subdirectories
            if not name.startswith(".") and name not in _EXCLUDED_DIRECTORIES
        )
        for filename in sorted(filenames):
            source = Path(directory) / filename
            if source.suffix != ".py" or source.is_symlink() or not source.is_file():
                continue
            files_checked += 1
            relative_path = source.relative_to(root).as_posix()
            try:
                compile(source.read_bytes(), relative_path, "exec", dont_inherit=True)
            except SyntaxError as error:
                findings.append(
                    Finding(
                        "error", "python-syntax", error.msg, relative_path, error.lineno
                    )
                )
            except OSError as error:
                findings.append(
                    Finding("error", "source-read", str(error), relative_path)
                )

    if files_checked == 0:
        findings.append(
            Finding("warning", "no-python-files", "No Python files found", ".")
        )

    return Report(root, files_checked, tuple(findings))


def _check_metadata(root: Path) -> list[Finding]:
    filename = "pyproject.toml"
    try:
        with (root / filename).open("rb") as stream:
            config = tomllib.load(stream)
    except FileNotFoundError:
        if any(
            (root / name).is_file()
            for name in ("setup.py", "setup.cfg", "requirements.txt")
        ):
            return []
        return [
            Finding(
                "warning", "missing-metadata", "No Python project metadata found", "."
            )
        ]
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as error:
        return [Finding("error", "invalid-pyproject", str(error), filename)]

    findings: list[Finding] = []
    for section in ("build-system", "project", "tool"):
        if section in config and not isinstance(config[section], dict):
            findings.append(
                Finding(
                    "error",
                    "invalid-pyproject",
                    f"{section} must be a TOML table",
                    filename,
                )
            )
    return findings
