"""Release metadata stays consistent, as the release workflow requires."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor import cli
from repodoctor._version import package_version

ROOT = Path(__file__).resolve().parents[1]


def project_metadata() -> dict[str, object]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    assert isinstance(project, dict)
    return project


def test_version_files_agree() -> None:
    version = project_metadata()["version"]
    for manifest in ("apps/vscode-extension", "apps/dashboard"):
        package = json.loads((ROOT / manifest / "package.json").read_text())
        lock = json.loads((ROOT / manifest / "package-lock.json").read_text())
        assert package["version"] == version, manifest
        assert lock["version"] == version, manifest
        assert lock["packages"][""]["version"] == version, manifest


def test_release_notes_and_changelog_cover_the_version() -> None:
    version = project_metadata()["version"]
    assert (ROOT / "docs" / "releases" / f"{version}.md").is_file()
    assert f"\n## {version}\n" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert f"docs/releases/{version}.md" in manifest


def test_distribution_name_is_the_published_one() -> None:
    # "repodoctor" is unavailable on PyPI; see docs/releasing.md.
    assert project_metadata()["name"] == "repodoctor-local"
    assert package_version() == project_metadata()["version"]


def test_dashboard_prefers_a_checkout_build_then_the_bundled_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "repodoctor"
    package.mkdir()
    monkeypatch.setattr(cli, "__file__", str(package / "cli.py"))
    assert cli.dashboard_assets() == package / "_dashboard"
    checkout = tmp_path / "apps" / "dashboard" / "out"
    checkout.mkdir(parents=True)
    (checkout / "index.html").write_text("<html></html>")
    assert cli.dashboard_assets() == checkout


def test_missing_dashboard_build_explains_the_install(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        cli.app, ["dashboard", str(tmp_path), "--assets", str(tmp_path / "none")]
    )
    assert result.exit_code == 2
    assert "repodoctor-local[dashboard]" in result.output
