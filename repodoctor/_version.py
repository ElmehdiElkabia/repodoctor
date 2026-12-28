"""Installed RepoDoctor version, shared by every presentation."""

from importlib.metadata import PackageNotFoundError, version


def package_version() -> str:
    try:
        return version("repodoctor")
    except PackageNotFoundError:
        return ""
