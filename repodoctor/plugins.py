"""Opt-in diagnostic plugins from installed Python packages.

A plugin package registers a `Plugin` under the `repodoctor.checks` entry
point group. A project enables it by name with `plugins = ["name"]` in its
RepoDoctor configuration. Plugins run inside the RepoDoctor process with the
operator's permissions, so only installed packages can be enabled, and
`REPODOCTOR_NO_PLUGINS=1` turns every plugin off on a machine.

Example plugin::

    from repodoctor.plugins import CheckContext, Finding, Plugin

    def check(context: CheckContext):
        if context.read_text("CODEOWNERS") is None:
            yield Finding("warning", "missing-codeowners", "No CODEOWNERS file",
                          ".", recommendation="Add a CODEOWNERS file.")

    plugin = Plugin(title="Team policy", check=check)
"""

import os
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .models import Finding, ProjectKind
from .project import Project, read_file, resolve_relative

__all__ = ["API_VERSION", "CheckContext", "Finding", "Plugin", "installed"]

API_VERSION = 1
ENTRY_POINT_GROUP = "repodoctor.checks"
DISABLE_VARIABLE = "REPODOCTOR_NO_PLUGINS"
PLUGIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
MAX_PLUGINS = 32
MAX_FINDINGS = 100
_CODE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_MAX_MESSAGE = 500
_MAX_RECOMMENDATION = 2000
_MAX_TITLE = 80


@dataclass(frozen=True)
class CheckContext:
    """Read-only information a plugin receives for one scan."""

    root: Path
    kinds: tuple[ProjectKind, ...]
    settings: Mapping[str, Any] = field(default_factory=dict)

    def read_text(self, relative: str) -> str | None:
        """Read a UTF-8 file under 2 MiB inside the repository.

        Returns None when the file is missing, unreadable, outside the
        repository, reached through a symlink, or not valid UTF-8.
        """
        path = resolve_relative(self.root, relative)
        if path is None:
            return None
        try:
            return read_file(path).decode("utf-8-sig")
        except (OSError, UnicodeError):
            return None


@dataclass(frozen=True)
class Plugin:
    """A check that yields RepoDoctor findings.

    `check` must not change the repository, start long-running work, or
    include secret values in findings. Finding codes use lowercase letters,
    digits, and hyphens; RepoDoctor prefixes them with the plugin name.
    """

    title: str
    check: Callable[[CheckContext], Iterable[Finding]]
    api_version: int = API_VERSION


@dataclass(frozen=True)
class InstalledPlugin:
    name: str
    distribution: str | None
    version: str | None


def _entry_points() -> tuple[EntryPoint, ...]:
    return tuple(entry_points(group=ENTRY_POINT_GROUP))


def installed() -> tuple[InstalledPlugin, ...]:
    """List registered plugins without importing them."""
    found = []
    for point in _entry_points():
        distribution = point.dist
        found.append(
            InstalledPlugin(
                point.name,
                distribution.name if distribution else None,
                distribution.version if distribution else None,
            )
        )
    return tuple(sorted(found, key=lambda item: (item.name, item.distribution or "")))


def _warning(code: str, message: str, path: str, recommendation: str) -> Finding:
    return Finding("warning", code, message, path, recommendation=recommendation)


def load(project: Project) -> tuple[list[tuple[str, Plugin]], list[Finding]]:
    """Import the plugins a project enables and report setup problems."""
    if not project.plugins:
        return [], []
    config = project.config_path
    if os.environ.get(DISABLE_VARIABLE, "") not in ("", "0"):
        return [], [
            _warning(
                "plugins-disabled",
                f"Plugins are disabled by {DISABLE_VARIABLE}",
                config,
                f"Unset {DISABLE_VARIABLE} to run the configured plugins.",
            )
        ]
    available: dict[str, list[EntryPoint]] = {}
    for point in _entry_points():
        available.setdefault(point.name, []).append(point)
    loaded: list[tuple[str, Plugin]] = []
    problems: list[Finding] = []
    for name in project.plugins:
        points = available.get(name, [])
        if len(points) != 1:
            problems.append(
                _warning(
                    "plugin-missing" if not points else "plugin-ambiguous",
                    f"Plugin {name} is not installed"
                    if not points
                    else f"More than one installed package provides plugin {name}",
                    config,
                    "Install the plugin package in the environment that runs RepoDoctor."
                    if not points
                    else "Uninstall all but one package that provides this plugin.",
                )
            )
            continue
        try:
            plugin = points[0].load()
        except Exception:  # noqa: BLE001 - third-party import failures vary
            plugin = None
        if (
            not isinstance(plugin, Plugin)
            or plugin.api_version != API_VERSION
            or not callable(plugin.check)
            or not isinstance(plugin.title, str)
            or not 0 < len(plugin.title) <= _MAX_TITLE
        ):
            problems.append(
                _warning(
                    "plugin-invalid",
                    f"Plugin {name} could not be loaded",
                    config,
                    f"Update the plugin to a version that supports RepoDoctor plugin API {API_VERSION}.",
                )
            )
            continue
        loaded.append((name, plugin))
    return loaded, problems


def _relative_path(path: str) -> bool:
    if path == ".":
        return True
    parts = path.split("/")
    return (
        0 < len(path) <= 4096
        and path.isprintable()
        and not path.startswith("/")
        and all(part not in ("", ".", "..") for part in parts)
    )


def _valid(finding: object) -> bool:
    if not isinstance(finding, Finding):
        return False
    return (
        finding.severity in ("error", "warning")
        and isinstance(finding.code, str)
        and bool(_CODE.fullmatch(finding.code))
        and isinstance(finding.message, str)
        and 0 < len(finding.message) <= _MAX_MESSAGE
        and finding.message.isprintable()
        and isinstance(finding.path, str)
        and _relative_path(finding.path)
        and (finding.line is None or (type(finding.line) is int and finding.line >= 1))
        and isinstance(finding.recommendation, str)
        and len(finding.recommendation) <= _MAX_RECOMMENDATION
    )


def run(name: str, plugin: Plugin, project: Project) -> Iterator[Finding]:
    """Run one plugin and yield its validated, namespaced findings."""
    context = CheckContext(
        project.root,
        tuple(project.kinds),
        MappingProxyType(dict(project.plugin_settings.get(name, {}))),
    )
    collected: list[Finding] = []
    failed = invalid = truncated = False
    try:
        for finding in plugin.check(context):
            if len(collected) >= MAX_FINDINGS:
                truncated = True
                break
            if _valid(finding):
                collected.append(replace(finding, code=f"{name}:{finding.code}"))
            else:
                invalid = True
    except Exception:  # noqa: BLE001 - a plugin failure must not end the scan
        failed = True
    yield from collected
    if failed:
        yield _warning(
            "plugin-failed",
            f"Plugin {name} stopped with an error",
            ".",
            "Report the problem to the plugin's maintainers. Its other results may be incomplete.",
        )
    if invalid:
        yield _warning(
            "plugin-invalid-finding",
            f"Plugin {name} returned findings RepoDoctor could not use",
            ".",
            "Check that the plugin returns RepoDoctor findings with valid codes, messages, and relative paths.",
        )
    if truncated:
        yield _warning(
            "plugin-findings-limited",
            f"Plugin {name} returned more than {MAX_FINDINGS} findings",
            ".",
            "Review the plugin's configuration to narrow its results.",
        )
