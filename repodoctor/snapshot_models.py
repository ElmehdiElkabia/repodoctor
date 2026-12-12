"""Versioned, sanitized snapshot format and strict untrusted JSON decoding."""

import re
from dataclasses import asdict, dataclass
from typing import Literal, TypeVar

from packaging.version import InvalidVersion, Version

from .project import parse_json

SNAPSHOT_VERSION = 1
MAX_SNAPSHOT_BYTES = 512 * 1024
MAX_INVENTORY = 1024
SYSTEMS = frozenset(
    {"linux", "darwin", "windows", "freebsd", "openbsd", "netbsd", "other"}
)
ARCHITECTURES = frozenset(
    {"x86_64", "x86", "arm64", "arm", "ppc64", "ppc64le", "riscv64", "s390x", "other"}
)
ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,254}")
PYTHON_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,252}[a-z0-9])?")
NODE_NAME = re.compile(
    r"(?:@[A-Za-z0-9_~-][A-Za-z0-9._~-]*/)?[A-Za-z0-9_~-][A-Za-z0-9._~-]*"
)
NODE_VERSION = re.compile(
    r"v?(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
SERVICE_NAME = re.compile(r"compose:[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")

VersionStatus = Literal["available", "missing", "incompatible", "unknown"]
PortStatus = Literal["free", "occupied", "unknown"]
EnvStatus = Literal["present", "missing", "unknown"]
ServiceStatus = Literal[
    "available", "unavailable", "listening", "not-listening", "unknown"
]


class SnapshotError(ValueError):
    """An invalid or unsupported snapshot."""


@dataclass(frozen=True)
class Platform:
    os: str
    architecture: str


@dataclass(frozen=True)
class VersionObservation:
    status: VersionStatus
    version: str | None = None


@dataclass(frozen=True)
class Snapshot:
    platform: Platform
    runtimes: dict[str, VersionObservation]
    dependencies: dict[str, VersionObservation]
    services: dict[str, ServiceStatus]
    ports: dict[str, PortStatus]
    environment: dict[str, EnvStatus]
    schema_version: int = SNAPSHOT_VERSION

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def public_version(language: str, value: str | None) -> str | None:
    if not value or len(value) > 128 or not value.isascii():
        return None
    if language == "python":
        try:
            return Version(value).public
        except InvalidVersion:
            return None
    if NODE_VERSION.fullmatch(value):
        return value.removeprefix("v").partition("+")[0]
    return None


def _object(value: object, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or value.keys() != keys:
        raise SnapshotError("Unrecognized or missing snapshot fields.")
    return value


def _inventory(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or len(value) > MAX_INVENTORY:
        raise SnapshotError("Invalid or oversized snapshot inventory.")
    return value


def _observations(
    value: object, *, dependencies: bool
) -> dict[str, VersionObservation]:
    result = {}
    for key, raw in _inventory(value).items():
        language, _, name = key.partition(":")
        item = _object(raw, {"status", "version"})
        version, status = item["version"], item["status"]
        valid_key = language in ("python", "node") and (
            (
                len(name) <= 254
                and bool(
                    (PYTHON_NAME if language == "python" else NODE_NAME).fullmatch(name)
                )
            )
            if dependencies
            else key == language
        )
        if (
            not valid_key
            or status not in ("available", "missing", "incompatible", "unknown")
            or (status == "available" and version is None)
            or (
                version is not None
                and (
                    not isinstance(version, str)
                    or public_version(language, version) != version
                    or status == "missing"
                )
            )
        ):
            raise SnapshotError("Invalid runtime or dependency observation.")
        result[key] = VersionObservation(status, version)
    return result


_Status = TypeVar("_Status", bound=str)
_PORT_STATUSES: tuple[PortStatus, ...] = ("free", "occupied", "unknown")
_ENV_STATUSES: tuple[EnvStatus, ...] = ("present", "missing", "unknown")
_SERVICE_STATUSES: tuple[ServiceStatus, ...] = (
    "available",
    "unavailable",
    "listening",
    "not-listening",
    "unknown",
)


def _statuses(
    value: object, keys: re.Pattern[str], choices: tuple[_Status, ...]
) -> dict[str, _Status]:
    result = {}
    for key, status in _inventory(value).items():
        if not keys.fullmatch(key):
            raise SnapshotError("Invalid snapshot inventory identifier.")
        for choice in choices:
            if status == choice:
                result[key] = choice
                break
        else:
            raise SnapshotError("Invalid snapshot inventory status.")
    return result


def parse_snapshot(data: bytes | str) -> Snapshot:
    try:
        encoded = data.encode("utf-8") if isinstance(data, str) else data
        if len(encoded) > MAX_SNAPSHOT_BYTES:
            raise SnapshotError("Snapshot exceeds the 512 KiB limit.")
        raw = parse_json(encoded.decode("utf-8"))
    except SnapshotError:
        raise
    except (ValueError, RecursionError):
        raise SnapshotError(
            "Expected valid UTF-8 JSON with unique object keys."
        ) from None
    if (
        not isinstance(raw, dict)
        or type(raw.get("schema_version")) is not int
        or raw["schema_version"] != SNAPSHOT_VERSION
    ):
        raise SnapshotError(
            "Unsupported environment snapshot version. Expected schema version 1."
        )
    item = _object(
        raw,
        {
            "schema_version",
            "platform",
            "runtimes",
            "dependencies",
            "ports",
            "services",
            "environment",
        },
    )
    platform = _object(item["platform"], {"os", "architecture"})
    system, architecture = platform["os"], platform["architecture"]
    if (
        not isinstance(system, str)
        or system not in SYSTEMS
        or not isinstance(architecture, str)
        or architecture not in ARCHITECTURES
    ):
        raise SnapshotError("Invalid platform observation.")
    ports = _statuses(item["ports"], re.compile(r"[1-9][0-9]{0,4}"), _PORT_STATUSES)
    if any(int(port) > 65535 for port in ports):
        raise SnapshotError("Invalid TCP port number.")
    services = _statuses(
        item["services"],
        re.compile(r"docker|" + SERVICE_NAME.pattern),
        _SERVICE_STATUSES,
    )
    for name, status in services.items():
        if status != "unknown" and (
            (name == "docker") != (status in ("available", "unavailable"))
        ):
            raise SnapshotError("Invalid service probe status.")
    return Snapshot(
        Platform(system, architecture),
        _observations(item["runtimes"], dependencies=False),
        _observations(item["dependencies"], dependencies=True),
        services,
        ports,
        _statuses(item["environment"], ENV_NAME, _ENV_STATUSES),
    )
