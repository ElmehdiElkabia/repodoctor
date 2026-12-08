"""Run static project checks and collect a single diagnostic report."""

from pathlib import Path

from .checks import environments, node
from .checks import python as python_checks
from .models import Finding, Report, Severity
from .project import load_project, validate_root

__all__ = ["Finding", "Report", "Severity", "diagnose"]


def diagnose(path: str | Path = ".") -> Report:
    """Scan a directory without running project code or installing dependencies."""
    project = load_project(validate_root(path))
    findings = project.findings
    if not project.kinds:
        findings.append(
            Finding(
                "warning",
                "missing-metadata",
                "No Python or Node.js project metadata found",
                ".",
                recommendation="Scan the directory containing pyproject.toml, requirements.txt, or package.json.",
            )
        )
    if "python" in project.kinds:
        findings.extend(python_checks.check_runtime(project))
        findings.extend(python_checks.check_dependencies(project))
    if "node" in project.kinds:
        findings.extend(node.check_runtime(project))
        findings.extend(node.check_dependencies(project))
    findings.extend(environments.check_env(project))
    findings.extend(environments.check_ports(project))
    findings.extend(environments.check_docker(project))

    files_checked = python_checks.check_source(project.root, findings)
    if not project.kinds or "python" in project.kinds:
        if files_checked == 0:
            findings.append(
                Finding(
                    "warning",
                    "no-python-files",
                    "No Python files found",
                    ".",
                    recommendation="Confirm that the Python sources are present in the checkout.",
                )
            )
        elif "python" not in project.kinds:
            project.kinds.append("python")
    return Report(project.root, files_checked, tuple(findings), tuple(project.kinds))
