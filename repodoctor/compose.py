"""Read static Docker Compose declarations without resolving executable configuration."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

import yaml

from .models import Finding
from .project import COMPOSE_FILES, Project

MAX_SERVICES = 48
MAX_RELATIONSHIPS = 32
_SERVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_PORT_NUMBER = re.compile(r"[0-9]{1,5}")


@dataclass(frozen=True)
class Port:
    target: int
    published: int | None
    protocol: str
    ipv4_loopback: bool = True
    publishes: bool = False
    host_ip: str | None = None


@dataclass(frozen=True)
class Service:
    name: str
    image: str | None
    builds_root: bool
    dependencies: tuple[str, ...]
    ports: tuple[Port, ...]


@dataclass(frozen=True)
class Compose:
    path: str
    services: tuple[Service, ...]
    truncated: bool = False


class ComposeLoader(yaml.BaseLoader):
    """Keep YAML scalars as strings and reject ambiguous maps."""


def _mapping(loader: ComposeLoader, node: yaml.MappingNode) -> dict[str, object]:
    result: dict[str, object] = {}
    for key_node, value_node in node.value:
        if not isinstance(key_node, yaml.ScalarNode) or key_node.value in result:
            raise yaml.YAMLError("Invalid or duplicate mapping key")
        result[key_node.value] = loader.construct_object(value_node)
    return result


ComposeLoader.add_constructor("tag:yaml.org,2002:map", _mapping)


def _port_number(value: object) -> int | None:
    if isinstance(value, str) and _PORT_NUMBER.fullmatch(value):
        number = int(value)
        if 1 <= number <= 65535:
            return number
    return None


def _ports(entries: list[object], exposed: bool = False) -> Iterator[Port]:
    for entry in entries[:MAX_RELATIONSHIPS]:
        if isinstance(entry, str):
            address, _, protocol = entry.partition("/")
            parts = address.rsplit(":", 2)
            if exposed and len(parts) > 1:
                continue
            target = _port_number(parts[-1])
            raw_host = parts[-2] if len(parts) > 1 else None
            bind_address: object = parts[0] if len(parts) == 3 else None
            protocol = protocol or "tcp"
        elif isinstance(entry, dict) and not exposed:
            target = _port_number(entry.get("target"))
            raw_host = entry.get("published")
            bind_address = entry.get("host_ip")
            protocol = entry.get("protocol", "tcp")
        else:
            continue
        if target is not None and protocol in ("tcp", "udp"):
            yield Port(
                target,
                _port_number(raw_host),
                protocol,
                bind_address in (None, "", "0.0.0.0", "127.0.0.1"),
                not exposed,
                bind_address if isinstance(bind_address, str) else None,
            )


def read_compose(project: Project) -> Compose | None:
    filename = next((name for name in COMPOSE_FILES if project.has_entry(name)), None)
    if filename is None:
        return None
    text = project.text(filename)
    if text is None:
        return None
    try:
        config = yaml.load(text, Loader=ComposeLoader)
        if not isinstance(config, dict) or not isinstance(config.get("services"), dict):
            raise TypeError("Expected a services mapping")
    except (yaml.YAMLError, TypeError, RecursionError):
        project.findings.append(
            Finding(
                "warning",
                "invalid-compose",
                "Could not read Compose service declarations",
                filename,
                recommendation="Check YAML syntax and the top-level services mapping.",
            )
        )
        return None

    raw_services = config["services"]
    truncated = len(raw_services) > MAX_SERVICES
    services = []
    for name, raw in list(raw_services.items())[:MAX_SERVICES]:
        if (
            not isinstance(name, str)
            or not _SERVICE_NAME.fullmatch(name)
            or not isinstance(raw, dict)
        ):
            continue
        build = raw.get("build")
        context = build.get("context") if isinstance(build, dict) else build
        image = raw.get("image")
        depends_on = raw.get("depends_on", ())
        if isinstance(depends_on, dict):
            depends_on = list(depends_on)
        depends_on = depends_on if isinstance(depends_on, list) else []
        ports = raw.get("ports")
        ports = ports if isinstance(ports, list) else []
        expose = raw.get("expose")
        expose = expose if isinstance(expose, list) else []
        truncated |= max(len(depends_on), len(ports), len(expose)) > MAX_RELATIONSHIPS
        services.append(
            Service(
                name,
                image if isinstance(image, str) else None,
                context in (".", "./"),
                tuple(
                    dependency
                    for dependency in depends_on[:MAX_RELATIONSHIPS]
                    if isinstance(dependency, str)
                ),
                tuple(dict.fromkeys((*_ports(ports), *_ports(expose, exposed=True)))),
            )
        )
    return Compose(filename, tuple(services), truncated)
