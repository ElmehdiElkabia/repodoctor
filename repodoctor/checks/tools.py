"""Run fixed local probes from a neutral working directory."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def executable(name: str, root: Path) -> Path | None:
    # Ignore relative entries, project-local tools, and links into the project.
    filename = f"{name}.exe" if os.name == "nt" else name
    for entry in os.get_exec_path():
        directory = Path(entry)
        if not directory.is_absolute():
            continue
        try:
            if directory.resolve().is_relative_to(root):
                continue
            candidate = shutil.which(str(directory / filename))
            if candidate:
                path = Path(candidate).resolve(strict=True)
                if not path.is_relative_to(root) and (
                    os.name != "nt" or path.suffix.lower() == ".exe"
                ):
                    return path
        except (OSError, RuntimeError):
            continue
    return None


def probe(tool: Path, *args: str) -> str | None:
    environment = {
        key: os.environ[key]
        for key in ("HOME", "USERPROFILE", "SYSTEMROOT", "SystemRoot", "WINDIR")
        if key in os.environ
    }
    try:
        with tempfile.TemporaryDirectory(prefix="repodoctor-probe-") as directory:
            environment["DOCKER_CONFIG"] = directory
            result = subprocess.run(
                [str(tool), *args],
                cwd=directory,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (
        result.stdout.decode("ascii", errors="replace").strip()
        if result.returncode == 0
        else None
    )
