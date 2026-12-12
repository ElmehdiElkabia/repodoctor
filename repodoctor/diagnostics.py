"""Run static project checks and collect a single diagnostic report."""

from collections.abc import Callable, Iterator
from pathlib import Path

from .checks import environments, node, services
from .checks import python as python_checks
from .models import CheckResult, CheckStatus, Finding, Report, Severity
from .project import Project, load_project, validate_root
from .root_causes import analyze

__all__ = ["Finding", "Report", "Severity", "diagnose"]


def diagnose(path: str | Path = ".") -> Report:
    """Scan a directory without running project code or installing dependencies."""
    project = load_project(validate_root(path))
    findings = project.findings
    checks: list[CheckResult] = []

    def record(check_id: str, title: str, start: int) -> None:
        related = findings[start:]
        status: CheckStatus = "passed"
        if any(finding.severity == "error" for finding in related):
            status = "failed"
        elif related:
            status = "warning"
        checks.append(
            CheckResult(check_id, title, status, tuple(range(start, len(findings))))
        )

    def run(
        check_id: str, title: str, check: Callable[[Project], Iterator[Finding]]
    ) -> None:
        start = len(findings)
        findings.extend(check(project))
        record(check_id, title, start)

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
    record("metadata", "Project metadata", 0)

    if "python" in project.kinds:
        run("python-runtime", "Python runtime", python_checks.check_runtime)
        if "dependencies" in project.python or project.has_file("requirements.txt"):
            run(
                "python-dependencies",
                "Python dependencies",
                python_checks.check_dependencies,
            )
    if "node" in project.kinds:
        run("node-runtime", "Node.js runtime", node.check_runtime)
        if any(
            section in project.node for section in ("dependencies", "devDependencies")
        ):
            run("node-dependencies", "Node.js dependencies", node.check_dependencies)
    if any(project.has_file(name) for name in environments.ENV_TEMPLATES):
        run("environment", "Environment variables", environments.check_env)
    if project.ports:
        run("ports", "Local TCP ports", environments.check_ports)
    if project.docker:
        run("docker", "Docker availability", environments.check_docker)

    for name, port in project.services.items():
        start = len(findings)
        findings.extend(services.check_service(name, port, project.config_path))
        record(f"service:{name}", name, start)

    start = len(findings)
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
    if files_checked or len(findings) > start:
        record("python-source", "Python source", start)
    return Report(
        project.root,
        files_checked,
        tuple(findings),
        tuple(project.kinds),
        tuple(checks),
        analyze(checks, findings, project.dependencies),
    )
