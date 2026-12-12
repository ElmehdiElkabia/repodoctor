"""Capture bounded observations without exporting project contents or local paths."""

import json
import os
import platform
import socket
from pathlib import Path

from .checks import environments, node
from .checks import python as python_checks
from .compose import read_compose
from .models import Finding
from .project import Project, load_project, parse_json, read_file, validate_root
from .snapshot_models import (
    ARCHITECTURES,
    ENV_NAME,
    MAX_INVENTORY,
    SYSTEMS,
    EnvStatus,
    Platform,
    PortStatus,
    ServiceStatus,
    Snapshot,
    SnapshotError,
    VersionObservation,
    parse_snapshot,
    public_version,
)

_ARCH_ALIASES = {
    "amd64": "x86_64",
    "x64": "x86_64",
    "aarch64": "arm64",
    "armv7l": "arm",
    "armv6l": "arm",
}
_MAX_SERVICE_PROBES = 16


def encode_snapshot(snapshot: Snapshot) -> str:
    compact = json.dumps(snapshot.to_dict(), sort_keys=True, separators=(",", ":"))
    data = compact + "\n"
    parse_snapshot(data)
    return data


def _platform() -> Platform:
    system, architecture = platform.system().lower(), platform.machine().lower()
    architecture = _ARCH_ALIASES.get(architecture, architecture)
    if architecture in ("i386", "i486", "i586", "i686"):
        architecture = "x86"
    return Platform(
        system if system in SYSTEMS else "other",
        architecture if architecture in ARCHITECTURES else "other",
    )


def _runtime(
    language: str,
    version: str | None,
    findings: list[Finding],
) -> VersionObservation:
    clean = public_version(language, version)
    if version is None:
        return VersionObservation("missing")
    if any(finding.severity == "error" for finding in findings):
        return VersionObservation("incompatible", clean)
    if clean is None or findings:
        return VersionObservation("unknown", clean)
    return VersionObservation("available", clean)


def _node_dependency(project: Project, name: str) -> VersionObservation:
    manifest = project.root / "node_modules" / name / "package.json"
    try:
        path = manifest.resolve(strict=True)
        if not path.is_relative_to(project.root):
            return VersionObservation("unknown")
        raw = parse_json(read_file(path))
        version = raw.get("version") if isinstance(raw, dict) else None
    except FileNotFoundError:
        return VersionObservation("missing")
    except (ValueError, OSError, RuntimeError):
        return VersionObservation("unknown")
    clean = public_version("node", version) if isinstance(version, str) else None
    return (
        VersionObservation("available", clean)
        if clean
        else VersionObservation("unknown")
    )


def _dependencies(project: Project) -> dict[str, VersionObservation]:
    result = {}
    if "python" in project.kinds:
        versions: dict[str, str | None] = {}
        incompatible: set[str] = set()
        for _ in python_checks.check_dependencies(
            project, versions=versions, incompatible=incompatible
        ):
            pass
        if len(versions) > MAX_INVENTORY:
            raise SnapshotError("Too many direct dependencies to export.")
        for name in sorted(versions):
            raw = versions[name]
            clean = public_version("python", raw)
            if raw is None:
                observation = VersionObservation("missing")
            elif name in incompatible:
                observation = VersionObservation("incompatible", clean)
            else:
                observation = (
                    VersionObservation("available", clean)
                    if clean
                    else VersionObservation("unknown")
                )
            result[f"python:{name}"] = observation

    if "node" in project.kinds:
        names, _ = node.declared_dependencies(project)
        pnp = project.has_file(".pnp.cjs") or project.has_file(".pnp.js")
        if len(names) + len(result) > MAX_INVENTORY:
            raise SnapshotError("Too many direct dependencies to export.")
        for name in sorted(names):
            if len(name) <= 254:
                result[f"node:{name}"] = (
                    VersionObservation("unknown")
                    if pnp
                    else _node_dependency(project, name)
                )
    return result


def _loopback_status(port: int) -> ServiceStatus:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.15):
            return "listening"
    except ConnectionRefusedError:
        return "not-listening"
    except OSError:
        return "unknown"


def _services(project: Project) -> dict[str, ServiceStatus]:
    services: dict[str, ServiceStatus] = {}
    if project.docker:
        findings = tuple(environments.check_docker(project))
        services["docker"] = "unavailable" if findings else "available"
    compose = read_compose(project)
    if compose:
        observed: dict[int, ServiceStatus] = {}
        for service in sorted(compose.services, key=lambda service: service.name):
            ports = {
                port.published
                for port in service.ports
                if port.protocol == "tcp"
                and port.published is not None
                and port.ipv4_loopback
            }
            for port in sorted(ports):
                if port not in observed and len(observed) < _MAX_SERVICE_PROBES:
                    observed[port] = _loopback_status(port)
            states = {observed.get(port, "unknown") for port in ports}
            services[f"compose:{service.name}"] = (
                "listening"
                if "listening" in states
                else "not-listening"
                if states == {"not-listening"}
                else "unknown"
            )
    return services


def capture(path: str | Path = ".") -> Snapshot:
    project = load_project(validate_root(path))
    runtimes = {}
    if "python" in project.kinds:
        runtimes["python"] = _runtime(
            "python",
            platform.python_version(),
            list(python_checks.check_runtime(project)),
        )
    if "node" in project.kinds:
        version = node.runtime_version(project)
        runtimes["node"] = _runtime(
            "node", version, list(node.check_runtime_version(project, version))
        )

    required = environments.required_environment(project)
    environment: dict[str, EnvStatus] = {}
    if required:
        local = environments.local_environment_names(project)
        for name in sorted(required):
            if not ENV_NAME.fullmatch(name):
                continue
            if name in os.environ or (local is not None and name in local):
                environment[name] = "present"
            else:
                environment[name] = "unknown" if local is None else "missing"

    ports: dict[str, PortStatus] = {}
    for port in project.ports:
        findings = tuple(environments.check_port(port))
        ports[str(port)] = (
            "occupied"
            if any(item.code == "port-occupied" for item in findings)
            else "unknown"
            if findings
            else "free"
        )
    return Snapshot(
        _platform(),
        runtimes,
        _dependencies(project),
        _services(project),
        ports,
        environment,
    )
