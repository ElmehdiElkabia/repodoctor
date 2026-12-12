"""Check configured local TCP listeners without sending application data."""

import socket
from collections.abc import Iterator

from ..models import Finding


def check_service(name: str, port: int, config_path: str) -> Iterator[Finding]:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            pass
    except ConnectionRefusedError:
        yield Finding(
            "error",
            "service-connection-refused",
            f"{name}: TCP connection to 127.0.0.1:{port} was refused",
            config_path,
            recommendation=f"Check that {name} is running and listening on port {port}.",
        )
    except OSError:
        yield Finding(
            "warning",
            "service-unverified",
            f"{name}: could not verify TCP connectivity to 127.0.0.1:{port}",
            config_path,
            recommendation=f"Check local connectivity and verify {name} with its health check.",
        )
