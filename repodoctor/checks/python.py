"""Check the active Python interpreter, distribution metadata, and source syntax."""

import os
import platform
import re
import site
import sys
import sysconfig
import warnings
from collections.abc import Iterator
from importlib.metadata import DistributionFinder, MetadataPathFinder
from itertools import islice
from pathlib import Path

from packaging.markers import UndefinedComparison, UndefinedEnvironmentName
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from ..models import Finding
from ..project import Project, read_file

_EXCLUDED_DIRECTORIES = {"__pycache__", "build", "dist", "node_modules", "venv"}
_MAX_SCAN_ENTRIES = 50_000
_MAX_SOURCE_BYTES = 64 * 1024 * 1024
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
    known_paths = {Path(path).resolve() for path in paths}
    active_paths = dict.fromkeys(
        path for path in sys.path if path and Path(path).resolve() in known_paths
    )
    installed: dict[str, str] = {}
    context = DistributionFinder.Context(path=list(active_paths))
    for dist in MetadataPathFinder.find_distributions(context):
        metadata = dist.metadata
        names = metadata.get_all("Name")
        versions = metadata.get_all("Version")
        if names and versions:
            installed.setdefault(canonicalize_name(names[0]), versions[0])
    return installed


def check_dependencies(
    project: Project,
    *,
    versions: dict[str, str | None] | None = None,
    incompatible: set[str] | None = None,
) -> Iterator[Finding]:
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
        name = canonicalize_name(requirement.name)
        project.python_dependencies.setdefault(name, filename)
        current = installed.get(name)
        if versions is not None:
            versions[name] = current
        if current is None:
            yield Finding(
                "error",
                "missing-python-dependency",
                f"Python dependency {requirement.name} is missing",
                filename,
                recommendation="Install the declared dependencies into the active Python environment.",
            )
        elif requirement.url:
            skipped_files.add(filename)
        elif requirement.specifier:
            try:
                compatible = requirement.specifier.contains(
                    Version(current), prereleases=True
                )
            except InvalidVersion:
                compatible = False
            if not compatible:
                if incompatible is not None:
                    incompatible.add(name)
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
            recommendation="Check requirement syntax and verify direct URLs and installer-specific directives manually.",
        )


def _source_files(root: Path, findings: list[Finding]) -> Iterator[Path]:
    directories = [root]
    remaining = _MAX_SCAN_ENTRIES
    while directories:
        directory = directories.pop()
        try:
            if directory.is_symlink():
                continue
            with os.scandir(directory) as stream:
                entries = list(islice(stream, remaining + 1))
            if len(entries) > remaining:
                findings.append(_scan_limit())
                return
            remaining -= len(entries)

            children = []
            for entry in sorted(entries, key=lambda item: item.name):
                if entry.is_symlink():
                    continue
                path = Path(entry.path)
                if entry.is_dir(follow_symlinks=False):
                    if (
                        not entry.name.startswith(".")
                        and entry.name not in _EXCLUDED_DIRECTORIES
                        and not (path / "pyvenv.cfg").is_file()
                    ):
                        children.append(path)
                elif path.suffix == ".py":
                    yield path
            directories.extend(reversed(children))
        except OSError:
            findings.append(
                Finding(
                    "error",
                    "directory-read",
                    "Could not read this directory",
                    directory.relative_to(root).as_posix(),
                    recommendation="Check the directory permissions and scan again.",
                )
            )


def check_source(root: Path, findings: list[Finding]) -> int:
    files_checked = 0
    source_bytes = 0
    for source in _source_files(root, findings):
        relative = source.relative_to(root).as_posix()
        try:
            data = read_file(source)
            source_bytes += len(data)
            if source_bytes > _MAX_SOURCE_BYTES:
                findings.append(_scan_limit())
                break
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                warnings.simplefilter("ignore", DeprecationWarning)
                compile(data, relative, "exec", dont_inherit=True)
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
        files_checked += 1
    return files_checked


def _scan_limit() -> Finding:
    return Finding(
        "warning",
        "python-scan-limited",
        "Python source scan reached its work limit",
        ".",
        recommendation="Scan a smaller directory to check the remaining Python files.",
    )
