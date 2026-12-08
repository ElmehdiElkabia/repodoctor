"""Check the active Python interpreter, distribution metadata, and source syntax."""

import os
import platform
import re
import site
import sysconfig
import warnings
from collections.abc import Iterator
from importlib.metadata import distributions
from pathlib import Path

from packaging.markers import UndefinedComparison, UndefinedEnvironmentName
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from ..models import Finding
from ..project import Project, read_file

_EXCLUDED_DIRECTORIES = {"__pycache__", "build", "dist", "node_modules", "venv"}
_PYTHON_PIN = re.compile(r"\d+(?:\.\d+){0,2}")


def check_runtime(project: Project) -> Iterator[Finding]:
    version = platform.python_version()
    requirements = []
    if "requires-python" in project.python:
        requirements.append(("pyproject.toml", project.python["requires-python"]))
    pin = project.text(".python-version")
    if pin is not None:
        pin = pin.strip()
        requirements.append(
            (".python-version", f"=={pin}.*" if _PYTHON_PIN.fullmatch(pin) else None)
        )
    for filename, constraint in requirements:
        try:
            if not isinstance(constraint, str):
                raise InvalidSpecifier()
            compatible = SpecifierSet(constraint).contains(version, prereleases=True)
        except InvalidSpecifier:
            yield Finding(
                "warning",
                "python-version-unverified",
                "Could not evaluate the Python version requirement",
                filename,
                recommendation="Check requires-python or use a numeric Python version in .python-version.",
            )
            continue
        if not compatible:
            yield Finding(
                "error",
                "python-version",
                f"Python {version} does not meet the project requirement",
                filename,
                recommendation="Activate the project's Python environment and run RepoDoctor with that interpreter.",
            )


def installed_distributions() -> dict[str, str]:
    # Avoid sys.path discovery so scanning a checkout cannot supply package metadata.
    paths = [sysconfig.get_path(name) for name in ("purelib", "platlib")]
    paths.extend(site.getsitepackages())
    if site.ENABLE_USER_SITE:
        paths.append(site.getusersitepackages())
    active_paths = dict.fromkeys(paths)
    installed: dict[str, str] = {}
    for dist in distributions(path=list(active_paths)):
        metadata = dist.metadata
        names = metadata.get_all("Name")
        versions = metadata.get_all("Version")
        if names and versions:
            installed.setdefault(canonicalize_name(names[0]), versions[0])
    return installed


def check_dependencies(project: Project) -> Iterator[Finding]:
    declared = project.python.get("dependencies", [])
    invalid = not isinstance(declared, list)
    requirements = (
        [("pyproject.toml", item) for item in declared]
        if isinstance(declared, list)
        else []
    )
    requirements_file = project.text("requirements.txt")
    if requirements_file is not None:
        for line in requirements_file.splitlines():
            item = re.split(r"\s+#", line, maxsplit=1)[0].strip()
            if item and not item.startswith("#"):
                requirements.append(("requirements.txt", item))

    installed = installed_distributions() if requirements else {}
    skipped_files = set()
    for filename, item in requirements:
        try:
            if not isinstance(item, str):
                raise InvalidRequirement()
            requirement = Requirement(item)
            if requirement.marker and not requirement.marker.evaluate({"extra": ""}):
                continue
        except (InvalidRequirement, UndefinedComparison, UndefinedEnvironmentName):
            skipped_files.add(filename)
            continue
        current = installed.get(canonicalize_name(requirement.name))
        if current is None:
            yield Finding(
                "error",
                "missing-python-dependency",
                f"Python dependency {requirement.name} is missing",
                filename,
                recommendation="Install the declared dependencies into the active Python environment.",
            )
        elif requirement.specifier:
            try:
                compatible = requirement.specifier.contains(
                    Version(current), prereleases=True
                )
            except InvalidVersion:
                compatible = False
            if not compatible:
                yield Finding(
                    "error",
                    "python-dependency-version",
                    f"Python dependency {requirement.name} has an incompatible version",
                    filename,
                    recommendation="Sync the active environment to the project's declared dependencies.",
                )
    if invalid:
        skipped_files.add("pyproject.toml")
    for filename in sorted(skipped_files):
        yield Finding(
            "warning",
            "python-dependencies-unverified",
            "Some Python dependency declarations could not be checked",
            filename,
            recommendation="Check the requirement syntax and verify installer-specific directives manually.",
        )


def check_source(root: Path, findings: list[Finding]) -> int:
    def record_walk_error(error: OSError) -> None:
        location = (
            Path(error.filename).relative_to(root) if error.filename else Path(".")
        )
        findings.append(
            Finding(
                "error",
                "directory-read",
                "Could not read this directory",
                location.as_posix(),
                recommendation="Check the directory permissions and scan again.",
            )
        )

    files_checked = 0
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
            if source.suffix != ".py" or source.is_symlink():
                continue
            relative = source.relative_to(root).as_posix()
            files_checked += 1
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", SyntaxWarning)
                    warnings.simplefilter("ignore", DeprecationWarning)
                    compile(read_file(source), relative, "exec", dont_inherit=True)
            except SyntaxError as error:
                findings.append(
                    Finding(
                        "error",
                        "python-syntax",
                        "Python could not compile this source file",
                        relative,
                        error.lineno,
                        "Check the syntax at the reported line using the project's supported Python version.",
                    )
                )
            except (OSError, OverflowError, RecursionError):
                findings.append(
                    Finding(
                        "error",
                        "source-read",
                        "Could not check this source file",
                        relative,
                        recommendation="Check permissions, file size, and whether the file is regular.",
                    )
                )
    return files_checked
