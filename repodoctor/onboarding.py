"""Build an ordered setup checklist for a fresh clone from one scan.

Step titles, details, and commands come from repository files, so they can be
shared. Status and finding references describe the machine that ran the scan.
RepoDoctor prints these commands and never runs them.
"""

import re
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import replace

from packaging.specifiers import InvalidSpecifier, SpecifierSet

from .checks.environments import required_environment
from .compose import Compose
from .models import CheckResult, Finding
from .onboarding_models import PHASES, OnboardingGuide, Step, StepStatus
from .project import Project

_SCRIPT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_.-]{0,63}")
_NODE_RANGE = re.compile(r"[0-9A-Za-z.<>=^~|*x \t-]{1,64}")
_PREFERRED_SCRIPTS = ("dev", "start", "build", "test", "lint")
_MAX_NAMES = 40


def _status(
    checks: dict[str, CheckResult], ids: Iterable[str]
) -> tuple[StepStatus, tuple[int, ...]]:
    results = [checks[check_id] for check_id in ids if check_id in checks]
    if not results:
        return "review", ()
    indexes = tuple(sorted({i for result in results for i in result.finding_indexes}))
    if any(result.status == "failed" for result in results):
        return "action", indexes
    if any(result.status == "warning" for result in results):
        return "review", indexes
    return "done", indexes


def _names(items: Sequence[str]) -> str:
    shown = ", ".join(items[:_MAX_NAMES])
    extra = len(items) - _MAX_NAMES
    return f"{shown}, and {extra} more" if extra > 0 else shown


def _quiet(project: Project) -> Project:
    # Re-reading files must not add duplicate findings to the scan.
    return replace(project, findings=[])


def _python_runtime(project: Project, checks: dict[str, CheckResult]) -> Step:
    sources: list[str] = []
    requirement = project.python.get("requires-python")
    detail = "Install a Python version the project supports."
    if isinstance(requirement, str):
        sources.append("pyproject.toml")
        try:
            SpecifierSet(requirement)
        except InvalidSpecifier:
            pass
        else:
            detail = f"Install Python {requirement.strip()}."
    commands = ["python --version"]
    if project.has_file(".python-version"):
        sources.append(".python-version")
        detail += " .python-version pins the version for tools such as pyenv."
        commands.insert(0, "pyenv install --skip-existing")
    status, indexes = _status(checks, ["python-runtime"])
    return Step(
        "python-runtime",
        "runtime",
        "Install a compatible Python",
        status,
        detail,
        tuple(commands),
        tuple(sources),
        indexes,
    )


def _node_runtime(project: Project, checks: dict[str, CheckResult]) -> Step:
    sources: list[str] = []
    detail = "Install a Node.js version the project supports."
    engines = project.node.get("engines")
    node_range = engines.get("node") if isinstance(engines, dict) else None
    if isinstance(node_range, str) and _NODE_RANGE.fullmatch(node_range.strip()):
        sources.append("package.json")
        detail = f"Install Node.js {node_range.strip()}."
    commands = ["node --version"]
    if project.has_file(".nvmrc"):
        sources.append(".nvmrc")
        commands.insert(0, "nvm install")
    elif project.has_file(".node-version"):
        sources.append(".node-version")
        detail += " .node-version pins the version for tools such as fnm."
    status, indexes = _status(checks, ["node-runtime"])
    return Step(
        "node-runtime",
        "runtime",
        "Install a compatible Node.js",
        status,
        detail,
        tuple(commands),
        tuple(sources),
        indexes,
    )


def _python_dependencies(
    project: Project, checks: dict[str, CheckResult]
) -> Step | None:
    managers = (
        ("uv.lock", "uv sync", "Install the locked dependencies with uv."),
        (
            "poetry.lock",
            "poetry install",
            "Install the locked dependencies with Poetry.",
        ),
        ("pdm.lock", "pdm install", "Install the locked dependencies with PDM."),
        (
            "Pipfile.lock",
            "pipenv sync --dev",
            "Install the locked dependencies with Pipenv.",
        ),
        ("Pipfile", "pipenv install --dev", "Install the dependencies with Pipenv."),
    )
    for lockfile, command, detail in managers:
        if project.has_file(lockfile):
            commands, sources = [command], [lockfile]
            break
    else:
        detail = "Create a virtual environment and install the declared dependencies."
        commands = ["python -m venv .venv", "source .venv/bin/activate"]
        sources = []
        for requirements in (
            "requirements.txt",
            "requirements-dev.txt",
            "dev-requirements.txt",
        ):
            if project.has_file(requirements):
                commands.append(f"python -m pip install -r {requirements}")
                sources.append(requirements)
        installable = [
            name
            for name in ("pyproject.toml", "setup.py", "setup.cfg")
            if project.has_file(name)
        ]
        if project.python or "setup.py" in installable or "setup.cfg" in installable:
            commands.append("python -m pip install -e .")
            sources.append(installable[0])
        if not sources:
            return None
    detail += (
        " Run RepoDoctor inside that environment to verify the installed packages."
    )
    status, indexes = _status(checks, ["python-dependencies"])
    return Step(
        "python-dependencies",
        "dependencies",
        "Install Python dependencies",
        status,
        detail,
        tuple(commands),
        tuple(sources),
        indexes,
    )


def _node_manager(project: Project) -> tuple[str, str, str | None]:
    """Return the package manager, its install command, and the lockfile."""
    if project.has_file("pnpm-lock.yaml"):
        return "pnpm", "pnpm install --frozen-lockfile", "pnpm-lock.yaml"
    if project.has_file("yarn.lock"):
        berry = project.has_file(".yarnrc.yml")
        command = (
            "yarn install --immutable" if berry else "yarn install --frozen-lockfile"
        )
        return "yarn", command, "yarn.lock"
    for lockfile in ("bun.lock", "bun.lockb"):
        if project.has_file(lockfile):
            return "bun", "bun install --frozen-lockfile", lockfile
    for lockfile in ("package-lock.json", "npm-shrinkwrap.json"):
        if project.has_file(lockfile):
            return "npm", "npm ci", lockfile
    return "npm", "npm install", None


def _node_dependencies(project: Project, checks: dict[str, CheckResult]) -> Step | None:
    if not any(
        section in project.node for section in ("dependencies", "devDependencies")
    ):
        return None
    manager, command, lockfile = _node_manager(project)
    commands = [command]
    # Corepack provisions pnpm and Yarn, but not Bun.
    if isinstance(project.node.get("packageManager"), str) and manager in (
        "pnpm",
        "yarn",
    ):
        commands.insert(0, "corepack enable")
    detail = (
        f"Install the locked dependencies with {manager}."
        if lockfile
        else "Install the declared dependencies. No lockfile was found, so versions can differ between machines."
    )
    status, indexes = _status(checks, ["node-dependencies"])
    return Step(
        "node-dependencies",
        "dependencies",
        "Install Node.js dependencies",
        status,
        detail,
        tuple(commands),
        ("package.json", *((lockfile,) if lockfile else ())),
        indexes,
    )


def _environment(project: Project, checks: dict[str, CheckResult]) -> Step | None:
    required = required_environment(_quiet(project))
    templates = sorted(set(required.values()))
    if not templates:
        return None
    names = list(required)
    commands = () if project.has_entry(".env") else (f"cp {templates[0]} .env",)
    status, indexes = _status(checks, ["environment"])
    return Step(
        "environment",
        "configuration",
        "Set the required environment variables",
        status,
        f"Set these variables in your shell or a local .env file: {_names(names)}. "
        "Keep .env out of version control.",
        commands,
        tuple(templates),
        indexes,
    )


def _ports(project: Project, checks: dict[str, CheckResult]) -> Step | None:
    if not project.ports:
        return None
    ports = [str(port) for port in project.ports]
    status, indexes = _status(checks, ["ports"])
    return Step(
        "ports",
        "configuration",
        "Free the configured TCP ports",
        status,
        f"Stop other programs that use TCP {'port' if len(ports) == 1 else 'ports'} {_names(ports)}.",
        (),
        (project.config_path,),
        indexes,
    )


def _services(
    project: Project, checks: dict[str, CheckResult], compose: Compose | None
) -> Step | None:
    services = [service.name for service in compose.services] if compose else []
    if not project.docker and not services:
        return None
    status, indexes = _status(checks, ["docker"])
    commands = ["docker version"]
    sources = [name for name in ("Dockerfile",) if project.has_file(name)]
    detail = "Start the local Docker daemon."
    if compose is not None and services:
        commands.append("docker compose up -d")
        sources.append(compose.path)
        detail += f" Docker Compose defines these services: {_names(services)}."
        if status == "done":
            # A responding daemon does not show that the services are running.
            status = "review"
    return Step(
        "services",
        "services",
        "Start Docker and project services",
        status,
        detail,
        tuple(commands),
        tuple(sources),
        indexes,
    )


def _declares_pytest(groups: object) -> bool:
    if not isinstance(groups, dict):
        return False
    return any(
        isinstance(requirement, str)
        and re.match(r"pytest(?![A-Za-z0-9_.-])", requirement.strip(), re.IGNORECASE)
        for requirements in groups.values()
        if isinstance(requirements, list)
        for requirement in requirements
    )


def _uses_pytest(project: Project) -> bool:
    """Detect pytest configuration or a declared pytest development dependency."""
    text = (
        _quiet(project).text("pyproject.toml")
        if project.has_file("pyproject.toml")
        else None
    )
    try:
        pyproject = tomllib.loads(text) if text else {}
    except tomllib.TOMLDecodeError:
        return False
    tool = pyproject.get("tool")
    return (
        (isinstance(tool, dict) and isinstance(tool.get("pytest"), dict))
        or _declares_pytest(project.python.get("optional-dependencies"))
        or _declares_pytest(pyproject.get("dependency-groups"))
    )


def _verification(project: Project) -> Step:
    commands: list[str] = []
    sources: list[str] = []
    scripts = project.node.get("scripts")
    if isinstance(scripts, dict):
        manager = _node_manager(project)[0]
        names = [
            name
            for name in _PREFERRED_SCRIPTS
            if isinstance(scripts.get(name), str) and _SCRIPT_NAME.fullmatch(name)
        ]
        commands.extend(f"{manager} run {name}" for name in names)
        if names:
            sources.append("package.json")
    tool = project.python.get("scripts")
    entry_points = (
        [
            name
            for name in tool
            if isinstance(name, str) and _SCRIPT_NAME.fullmatch(name)
        ]
        if isinstance(tool, dict)
        else []
    )
    commands.extend(f"{name} --help" for name in entry_points[:3])
    if entry_points:
        sources.append("pyproject.toml")
    if project.has_file("pytest.ini"):
        commands.append("python -m pytest")
        sources.append("pytest.ini")
    elif _uses_pytest(project):
        commands.append("python -m pytest")
        sources.append("pyproject.toml")
    commands.append("repodoctor scan .")
    return Step(
        "verify",
        "verification",
        "Verify the setup",
        "review",
        "Run the project's own checks, then scan again to confirm that no blockers remain.",
        tuple(commands),
        tuple(dict.fromkeys(sources)),
    )


def build_guide(
    project: Project,
    findings: Sequence[Finding],
    checks: Sequence[CheckResult],
    compose: Compose | None,
) -> OnboardingGuide:
    by_id = {check.id: check for check in checks}
    steps: list[Step | None] = []
    if "python" in project.kinds:
        steps.append(_python_runtime(project, by_id))
    if "node" in project.kinds:
        steps.append(_node_runtime(project, by_id))
    if "python" in project.kinds:
        steps.append(_python_dependencies(project, by_id))
    if "node" in project.kinds:
        steps.append(_node_dependencies(project, by_id))
    steps.extend((_environment(project, by_id), _ports(project, by_id)))
    steps.append(_services(project, by_id, compose))
    steps.append(_verification(project))

    if "security" in by_id and by_id["security"].finding_indexes:
        status, indexes = _status(by_id, ["security"])
        steps.append(
            Step(
                "security",
                "follow_up",
                "Resolve security findings before committing",
                status,
                "Rotate exposed credentials and keep secrets out of tracked files.",
                (),
                (),
                indexes,
            )
        )
    present = [step for step in steps if step is not None]
    covered = {index for step in present for index in step.finding_indexes}
    remaining = tuple(i for i in range(len(findings)) if i not in covered)
    if remaining:
        present.append(
            Step(
                "remaining-findings",
                "follow_up",
                "Resolve the remaining scan findings",
                "action"
                if any(findings[i].severity == "error" for i in remaining)
                else "review",
                "Address these findings using the recommendations in the scan report.",
                (),
                (),
                remaining,
            )
        )
    return OnboardingGuide(tuple(present))


def to_markdown(guide: OnboardingGuide, project_name: str) -> str:
    """Render the shareable setup checklist without machine-specific results."""
    name = "".join(char for char in project_name if char.isprintable()) or "project"
    lines = [
        f"# Set up {name}",
        "",
        "Generated by RepoDoctor from the repository's manifests. Run the steps in",
        "order from the repository root, then run `repodoctor scan .` to check for",
        "remaining blockers.",
    ]
    number = 0
    for phase, title in PHASES.items():
        steps = [step for step in guide.steps if step.phase == phase]
        if phase == "follow_up" or not steps:
            continue
        lines += ["", f"## {title}"]
        for step in steps:
            number += 1
            lines += ["", f"{number}. [ ] **{step.title}.** {step.detail}"]
            if step.commands:
                lines += ["", "   ```sh", *(f"   {c}" for c in step.commands), "   ```"]
            if step.sources:
                files = ", ".join(f"`{source}`" for source in step.sources)
                lines += ["", f"   Source: {files}"]
    return "\n".join(lines) + "\n"
