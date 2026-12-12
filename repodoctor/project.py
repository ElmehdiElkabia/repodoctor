"""Load bounded, static project metadata and validate scanner settings."""

import json
import os
import re
import stat
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import Dependency, Finding, ProjectKind

_SERVICE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,39}")
_CHECK_IDS = {
    "metadata",
    "python-runtime",
    "python-dependencies",
    "python-source",
    "node-runtime",
    "node-dependencies",
    "environment",
    "ports",
    "docker",
}
_MAX_FILE_BYTES = 2 * 1024 * 1024


def read_file(path: Path, *, dir_fd: int | None = None) -> bytes:
    """Read a bounded regular file without opening pipes or following links."""
    if not stat.S_ISREG(os.stat(path, dir_fd=dir_fd, follow_symlinks=False).st_mode):
        raise OSError("Not a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags, dir_fd=dir_fd), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise OSError("Not a regular file")
        data = stream.read(_MAX_FILE_BYTES + 1)
    if len(data) > _MAX_FILE_BYTES:
        raise OSError("File exceeds scan size limit")
    return data


def validate_root(path: str | Path) -> Path:
    root = Path(path).resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")
    return root


@dataclass
class Project:
    root: Path
    kinds: list[ProjectKind] = field(default_factory=list)
    python: dict[str, Any] = field(default_factory=dict)
    node: dict[str, Any] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    ports: tuple[int, ...] = ()
    docker: bool = False
    config_path: str = "pyproject.toml"
    services: dict[str, int] = field(default_factory=dict)
    dependencies: tuple[Dependency, ...] = ()

    def has_file(self, name: str) -> bool:
        path = self.root / name
        return path.is_symlink() or path.is_file()

    def text(self, filename: str) -> str | None:
        try:
            return read_file(self.root / filename).decode("utf-8-sig")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError):
            self.findings.append(
                Finding(
                    "warning",
                    "file-read",
                    "Could not read this file safely",
                    filename,
                    recommendation="Use a regular UTF-8 file under 2 MiB and check its permissions.",
                )
            )
            return None


def _load_manifest(project: Project, filename: str) -> dict[str, Any]:
    try:
        data = read_file(project.root / filename)
        parsed = (
            tomllib.loads(data.decode("utf-8"))
            if filename.endswith(".toml")
            else json.loads(data)
        )
        if not isinstance(parsed, dict):
            raise TypeError("Manifest root must be an object")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, RecursionError):
        project.findings.append(
            Finding(
                "error",
                "invalid-pyproject"
                if filename == "pyproject.toml"
                else "invalid-manifest",
                "Could not read a valid project manifest",
                filename,
                recommendation="Check the file format and use a readable regular file under 2 MiB.",
            )
        )
        return {}
    return parsed


def load_project(root: Path) -> Project:
    project = Project(root)
    python_markers = (
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        ".python-version",
    )
    if any(project.has_file(name) for name in python_markers):
        project.kinds.append("python")
    if any(
        project.has_file(name) for name in ("package.json", ".nvmrc", ".node-version")
    ):
        project.kinds.append("node")

    pyproject = _load_manifest(project, "pyproject.toml")
    project.node = _load_manifest(project, "package.json")
    for section in ("build-system", "project", "tool"):
        if section in pyproject and not isinstance(pyproject[section], dict):
            project.findings.append(
                Finding(
                    "error",
                    "invalid-pyproject",
                    f"{section} must be a TOML table",
                    "pyproject.toml",
                    recommendation=f"Declare [{section}] as a TOML table.",
                )
            )
            pyproject.pop(section)
    project.python = pyproject.get("project", {})

    config_path = (
        "repodoctor.toml" if project.has_file("repodoctor.toml") else "pyproject.toml"
    )
    project.config_path = config_path
    config = (
        _load_manifest(project, config_path)
        if config_path == "repodoctor.toml"
        else pyproject.get("tool", {}).get("repodoctor", {})
    )
    if not isinstance(config, dict):
        config = {}
        project.findings.append(
            Finding(
                "error",
                "invalid-config",
                "RepoDoctor configuration must be a table",
                config_path,
                recommendation="Use a [tool.repodoctor] table in pyproject.toml.",
            )
        )
    ports = config.get("ports", [])
    if (
        isinstance(ports, list)
        and len(ports) <= 32
        and all(type(port) is int and 1 <= port <= 65535 for port in ports)
    ):
        project.ports = tuple(dict.fromkeys(ports))
    else:
        project.findings.append(
            Finding(
                "error",
                "invalid-ports",
                "Expected up to 32 TCP ports between 1 and 65535",
                config_path,
                recommendation="Set ports to a TOML array of integer port numbers.",
            )
        )
    docker = config.get("docker")
    if "docker" in config and not isinstance(docker, bool):
        project.findings.append(
            Finding(
                "error",
                "invalid-docker-setting",
                "Docker setting must be a Boolean",
                config_path,
                recommendation="Set docker to true or false.",
            )
        )
    project.docker = (
        docker
        if isinstance(docker, bool)
        else any(
            project.has_file(name)
            for name in (
                "Dockerfile",
                "compose.yaml",
                "compose.yml",
                "docker-compose.yml",
                "docker-compose.yaml",
            )
        )
    )
    _load_graph(project, config)
    return project


def _load_graph(project: Project, config: dict[str, Any]) -> None:
    services = config.get("services", {})
    if (
        isinstance(services, dict)
        and len(services) <= 16
        and all(
            _SERVICE_NAME.fullmatch(name) and type(port) is int and 1 <= port <= 65535
            for name, port in services.items()
        )
    ):
        project.services = dict(sorted(services.items()))
    else:
        project.findings.append(
            Finding(
                "error",
                "invalid-services",
                "Expected up to 16 named local TCP services",
                project.config_path,
                recommendation="Use a services table mapping service names to integer ports from 1 to 65535.",
            )
        )

    check_ids = _CHECK_IDS | {f"service:{name}" for name in project.services}
    dependencies = config.get("dependencies", {})
    if (
        isinstance(dependencies, dict)
        and dependencies.keys() <= check_ids
        and all(
            isinstance(prerequisites, list)
            and len(prerequisites) <= len(check_ids)
            and all(
                isinstance(item, str) and item in check_ids for item in prerequisites
            )
            for prerequisites in dependencies.values()
        )
    ):
        project.dependencies = tuple(
            sorted(
                {
                    Dependency(prerequisite, dependent)
                    for dependent, prerequisites in dependencies.items()
                    for prerequisite in prerequisites
                }
            )
        )
    else:
        project.findings.append(
            Finding(
                "error",
                "invalid-dependency-graph",
                "Expected a dependency table mapping known check IDs to prerequisite check IDs",
                project.config_path,
                recommendation="Use diagnostic check IDs or service:<name> for configured services.",
            )
        )
