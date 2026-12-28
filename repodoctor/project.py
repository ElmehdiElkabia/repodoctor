"""Load bounded, static project metadata and validate scanner settings."""

import json
import os
import re
import stat
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import Finding, ProjectKind

COMPOSE_FILES = (
    "compose.yaml",
    "compose.yml",
    "docker-compose.yaml",
    "docker-compose.yml",
)

_MAX_FILE_BYTES = 2 * 1024 * 1024


def read_file(
    path: Path, *, dir_fd: int | None = None, limit: int = _MAX_FILE_BYTES
) -> bytes:
    """Read a bounded regular file without opening pipes or following links."""
    if not stat.S_ISREG(os.stat(path, dir_fd=dir_fd, follow_symlinks=False).st_mode):
        raise OSError("Not a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags, dir_fd=dir_fd), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise OSError("Not a regular file")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise OSError("File exceeds scan size limit")
    return data


def resolve_relative(root: Path, relative: str) -> Path | None:
    """Map a slash-separated relative path inside root, refusing escapes.

    Absolute paths, empty, "." and ".." segments, and paths that pass through
    symlinked directories return None. Read the result with read_file, which
    also refuses a symlinked final component.
    """
    parts = relative.split("/")
    if relative.startswith("/") or any(part in ("", ".", "..") for part in parts):
        return None
    path = root.joinpath(*parts)
    return path if path.parent.resolve() == path.parent else None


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
    config_path: str = "pyproject.toml"
    python_dependencies: dict[str, str] = field(default_factory=dict)
    docker: bool = False
    security: bool = True
    security_exclude: tuple[str, ...] = ()
    plugins: tuple[str, ...] = ()
    plugin_settings: dict[str, dict[str, Any]] = field(default_factory=dict)
    labs: tuple[str, ...] = ()
    # Problems with the labs setting. Reported in the labs section only, so
    # the setting can never change stable findings or exit codes.
    lab_notices: tuple[str, ...] = ()

    def has_file(self, name: str) -> bool:
        path = self.root / name
        return path.is_symlink() or path.is_file()

    def has_entry(self, name: str) -> bool:
        path = self.root / name
        return path.is_symlink() or path.exists()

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


def _unique_json_object(entries: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in entries:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError("Invalid JSON constant")


def parse_json(data: bytes | str) -> Any:
    return json.loads(
        data,
        object_pairs_hook=_unique_json_object,
        parse_constant=_reject_json_constant,
    )


def _load_manifest(project: Project, filename: str) -> dict[str, Any]:
    try:
        data = read_file(project.root / filename)
        parsed = (
            tomllib.loads(data.decode("utf-8"))
            if filename.endswith(".toml")
            else parse_json(data)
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


_PLUGIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def _load_plugin_settings(project: Project, config: dict[str, Any]) -> None:
    plugins = config.get("plugins", [])
    settings = config.get("plugin_settings", {})
    if not (
        isinstance(plugins, list)
        and len(plugins) <= 32
        and all(
            isinstance(name, str) and _PLUGIN_NAME.fullmatch(name) for name in plugins
        )
    ):
        project.findings.append(
            Finding(
                "error",
                "invalid-plugins-setting",
                "Expected up to 32 plugin names",
                project.config_path,
                recommendation='Set plugins to a TOML array of installed plugin names such as ["team-policy"].',
            )
        )
        return
    if not (
        isinstance(settings, dict)
        and all(isinstance(value, dict) for value in settings.values())
    ):
        project.findings.append(
            Finding(
                "error",
                "invalid-plugins-setting",
                "plugin_settings must contain one table per plugin",
                project.config_path,
                recommendation="Use [plugin_settings.<name>] tables for plugin options.",
            )
        )
        return
    project.plugins = tuple(dict.fromkeys(plugins))
    project.plugin_settings = settings


def _load_labs(project: Project, config: dict[str, Any]) -> None:
    labs = config.get("labs", [])
    if (
        isinstance(labs, list)
        and len(labs) <= 16
        and all(isinstance(name, str) and _PLUGIN_NAME.fullmatch(name) for name in labs)
    ):
        project.labs = tuple(dict.fromkeys(labs))
    else:
        project.lab_notices = (
            (
                f"The labs setting in {project.config_path} was ignored: use a TOML "
                'array of up to 16 experiment names such as ["lockfile-sync"].'
            ),
        )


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
    security = config.get("security", True)
    exclude = config.get("security_exclude", [])
    if isinstance(security, bool):
        project.security = security
    else:
        project.findings.append(
            Finding(
                "error",
                "invalid-security-setting",
                "Security setting must be a Boolean",
                config_path,
                recommendation="Set security to true or false.",
            )
        )
    if (
        isinstance(exclude, list)
        and len(exclude) <= 64
        and all(
            isinstance(pattern, str) and 0 < len(pattern) <= 256 for pattern in exclude
        )
    ):
        project.security_exclude = tuple(exclude)
    else:
        project.findings.append(
            Finding(
                "error",
                "invalid-security-setting",
                "Expected up to 64 security_exclude path patterns",
                config_path,
                recommendation='Set security_exclude to a TOML array of glob strings such as "tests/fixtures/*".',
            )
        )
    _load_plugin_settings(project, config)
    _load_labs(project, config)
    project.docker = (
        docker
        if isinstance(docker, bool)
        else any(project.has_file(name) for name in ("Dockerfile", *COMPOSE_FILES))
    )
    return project
