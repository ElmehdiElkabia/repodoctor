"""Installed RepoDoctor version, shared by every presentation."""

from importlib.metadata import PackageNotFoundError, version

# The distribution was renamed from "repodoctor" in 0.2.0.
DISTRIBUTIONS = ("repodoctor-local", "repodoctor")


def package_version() -> str:
    for name in DISTRIBUTIONS:
        try:
            return version(name)
        except PackageNotFoundError:
            continue
    return ""
