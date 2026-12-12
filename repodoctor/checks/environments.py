"""Check environment variable names, local TCP ports, and Docker readiness."""

import errno
import os
import re
import socket
from collections.abc import Iterator
from io import StringIO

from dotenv.parser import parse_stream

from ..models import Finding
from ..project import Project
from .tools import executable, probe

ENV_TEMPLATES = (".env.example", ".env.sample", ".env.template")
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _env_names(
    project: Project, filename: str, *, require_assignment: bool
) -> set[str] | None:
    text = project.text(filename)
    if text is None:
        return None if project.has_entry(filename) else set()
    names = set()
    for binding in parse_stream(StringIO(text)):
        if binding.error or (
            binding.key is not None and not _ENV_NAME.fullmatch(binding.key)
        ):
            project.findings.append(
                Finding(
                    "warning",
                    "invalid-env-entry",
                    "Could not parse an environment variable declaration",
                    filename,
                    binding.original.line,
                    "Check the variable name and quoting at the reported line.",
                )
            )
        elif binding.key and (not require_assignment or binding.value is not None):
            names.add(binding.key)
    return names


def required_environment(project: Project) -> dict[str, str]:
    required: dict[str, str] = {}
    for filename in ENV_TEMPLATES:
        for name in sorted(
            _env_names(project, filename, require_assignment=False) or ()
        ):
            required.setdefault(name, filename)
    return required


def local_environment_names(project: Project) -> set[str] | None:
    return _env_names(project, ".env", require_assignment=True)


def check_env(project: Project) -> Iterator[Finding]:
    required = required_environment(project)
    if not required:
        return
    available = local_environment_names(project)
    if available is None:
        return
    for name, filename in required.items():
        if name not in available and name not in os.environ:
            yield Finding(
                "error",
                "missing-env",
                f"Environment variable {name} is missing",
                filename,
                recommendation=f"Set {name} in your shell or local .env file using the project's setup guide.",
            )


def check_port(port: int) -> Iterator[Finding]:
    bound = False
    for family, address in ((socket.AF_INET, "0.0.0.0"), (socket.AF_INET6, "::")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                if family == socket.AF_INET6:
                    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                sock.bind((address, port))
                bound = True
        except OSError as error:
            if error.errno in (
                errno.EAFNOSUPPORT,
                errno.EADDRNOTAVAIL,
                errno.EPROTONOSUPPORT,
            ):
                continue
            if error.errno == errno.EADDRINUSE:
                yield Finding(
                    "error",
                    "port-occupied",
                    f"TCP port {port} is occupied",
                    ".",
                    recommendation=f"Free port {port} or configure the application to use another port.",
                )
            else:
                yield Finding(
                    "warning",
                    "port-unavailable",
                    f"Could not check TCP port {port}",
                    ".",
                    recommendation="Check local permissions and port reservations.",
                )
            break
    else:
        if not bound:
            yield Finding(
                "warning",
                "port-unavailable",
                f"Could not check TCP port {port}",
                ".",
                recommendation="Check whether the operating system provides an IPv4 or IPv6 TCP socket.",
            )


def check_docker(project: Project) -> Iterator[Finding]:
    if not project.docker:
        return
    docker = executable("docker", project.root)
    if docker is None:
        yield Finding(
            "error",
            "docker-missing",
            "Docker CLI was not found on PATH",
            ".",
            recommendation="Install Docker Engine or Docker Desktop and add its CLI to PATH.",
        )
        return
    endpoint = (
        "npipe:////./pipe/docker_engine"
        if os.name == "nt"
        else "unix:///var/run/docker.sock"
    )
    if not probe(
        docker, "--host", endpoint, "version", "--format", "{{.Server.Version}}"
    ):
        yield Finding(
            "error",
            "docker-unavailable",
            "The default local Docker daemon did not respond",
            ".",
            recommendation="Start Docker and check your permissions for the default local daemon.",
        )
