"""Check Node.js runtime requirements and installed direct dependencies."""

import re
from collections.abc import Iterator

from nodesemver import Range  # type: ignore[import-untyped]

from ..models import Finding
from ..project import Project
from .tools import executable, probe

_NODE_VERSION = re.compile(r"v?\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.+-]+)?")
_PACKAGE_NAME = re.compile(
    r"(?:@[a-zA-Z0-9_~-][a-zA-Z0-9._~-]*/)?[a-zA-Z0-9_~-][a-zA-Z0-9._~-]*"
)


def runtime_version(project: Project) -> str | None:
    tool = executable("node", project.root)
    version = probe(tool, "--version") if tool else None
    return version if version and _NODE_VERSION.fullmatch(version) else None


def check_runtime(project: Project) -> Iterator[Finding]:
    yield from check_runtime_version(project, runtime_version(project))


def check_runtime_version(project: Project, version: str | None) -> Iterator[Finding]:
    if version is None:
        yield Finding(
            "error",
            "node-unavailable",
            "A working Node.js runtime was not found on PATH",
            ".",
            recommendation="Install or activate the Node.js version specified by the project.",
        )
        return
    engines = project.node.get("engines", {})
    if "engines" in project.node and not isinstance(engines, dict):
        yield _invalid_range("package.json")
        engines = {}
    constraints = [("package.json", engines["node"])] if "node" in engines else []
    for filename in (".nvmrc", ".node-version"):
        text = project.text(filename)
        if text is not None:
            constraints.append((filename, text.partition("#")[0].strip()))
    for filename, constraint in constraints:
        try:
            if (
                not isinstance(constraint, str)
                or not constraint.strip()
                or len(constraint) > 256
            ):
                raise ValueError("Invalid range")
            compatible = Range(constraint, loose=False).test(version)
        except (ValueError, TypeError):
            yield _invalid_range(filename)
            continue
        if not compatible:
            yield Finding(
                "error",
                "node-version",
                f"Node.js {version} does not meet the project requirement",
                filename,
                recommendation="Activate a Node.js release that satisfies the version declared in this file.",
            )


def _invalid_range(filename: str) -> Finding:
    return Finding(
        "warning",
        "node-version-unverified",
        "Could not evaluate the Node.js version requirement",
        filename,
        recommendation="Resolve version manager aliases manually or use an explicit npm version range.",
    )


def declared_dependencies(project: Project) -> tuple[set[str], bool]:
    names: set[str] = set()
    invalid = False
    for section in ("dependencies", "devDependencies"):
        entries = project.node.get(section, {})
        if not isinstance(entries, dict):
            invalid = True
            continue
        for name, requirement in entries.items():
            if _PACKAGE_NAME.fullmatch(name) and isinstance(requirement, str):
                names.add(name)
            else:
                invalid = True
    optional = project.node.get("optionalDependencies")
    if isinstance(optional, dict):
        names.difference_update(optional)
    return names, invalid


def check_dependencies(project: Project) -> Iterator[Finding]:
    names, invalid = declared_dependencies(project)
    if invalid:
        yield Finding(
            "error",
            "invalid-node-dependencies",
            "Invalid dependency declarations",
            "package.json",
            recommendation="Use an object mapping valid npm package names to version strings.",
        )
    if not names:
        return
    if project.has_file(".pnp.cjs") or project.has_file(".pnp.js"):
        yield Finding(
            "warning",
            "node-dependencies-unverified",
            "Yarn Plug'n'Play dependencies require a manual check",
            "package.json",
            recommendation="Verify the install with Yarn in your trusted development environment.",
        )
        return
    for name in sorted(names):
        if not (project.root / "node_modules" / name / "package.json").is_file():
            yield Finding(
                "error",
                "missing-node-dependency",
                f"Node.js dependency {name} is missing",
                "package.json",
                recommendation="Run the project's documented package manager install command in a trusted checkout.",
            )
