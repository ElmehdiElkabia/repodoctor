import json
import textwrap
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor import plugins
from repodoctor.cli import app
from repodoctor.diagnostics import diagnose
from repodoctor.models import Report

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "plugins" / "codeowners"


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "site"
    directory.mkdir()
    monkeypatch.syspath_prepend(str(directory))
    monkeypatch.delenv(plugins.DISABLE_VARIABLE, raising=False)
    return directory


def register(
    site: Path, distribution: str, entries: dict[str, str], source: str = ""
) -> None:
    """Install a plugin the way pip would: a module and its dist-info."""
    module = distribution.replace("-", "_")
    if source:
        (site / f"{module}.py").write_text(textwrap.dedent(source))
    info = site / f"{module}-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {distribution}\nVersion: 1.0\n"
    )
    lines = "".join(f"{name} = {target}\n" for name, target in entries.items())
    (info / "entry_points.txt").write_text(f"[repodoctor.checks]\n{lines}")


def project(tmp_path: Path, config: str) -> Path:
    root = tmp_path / "project"
    root.mkdir(exist_ok=True)
    (root / "repodoctor.toml").write_text(textwrap.dedent(config))
    return root


def plugin_results(report: Report) -> list[tuple[str, str]]:
    return [
        (finding.severity, finding.code)
        for finding in report.findings
        if finding.code.startswith("plugin") or ":" in finding.code
    ]


POLICY = """
    from pathlib import Path

    from repodoctor.plugins import Finding, Plugin

    def check(context):
        yield Finding(
            "error",
            "missing-license",
            "No LICENSE file",
            ".",
            recommendation=context.settings.get("advice", ""),
        )
        if context.read_text("../outside.txt") is not None:
            yield Finding("error", "escaped", "Read outside the root", ".")
        if context.read_text("linked.txt") is not None:
            yield Finding("error", "followed-link", "Followed a symlink", ".")
        if context.read_text("notes.txt") == "kept":
            yield Finding("warning", "notes", "Read a file", "notes.txt", 1)
        try:
            context.settings["advice"] = "changed"
        except TypeError:
            pass
        else:
            yield Finding("error", "mutable", "Settings were writable", ".")

    plugin = Plugin(title="Team policy", check=check)
"""


def test_enabled_plugin_findings_are_namespaced_and_sandboxed_to_reads(
    tmp_path: Path, site: Path
) -> None:
    register(site, "team-policy", {"policy": "team_policy:plugin"}, POLICY)
    root = project(
        tmp_path,
        """
        plugins = ["policy"]
        [plugin_settings.policy]
        advice = "Add a LICENSE file."
        """,
    )
    (tmp_path / "outside.txt").write_text("secret")
    (root / "linked.txt").symlink_to(tmp_path / "outside.txt")
    (root / "notes.txt").write_text("kept")

    report = diagnose(root)

    assert plugin_results(report) == [
        ("error", "policy:missing-license"),
        ("warning", "policy:notes"),
    ]
    assert report.findings[-2].recommendation == "Add a LICENSE file."
    check = next(check for check in report.checks if check.id == "plugin:policy")
    assert (check.title, check.status) == ("Team policy", "failed")
    assert report.has_errors
    guide = {step.id: step for step in report.onboarding.steps}
    assert set(check.finding_indexes) <= set(
        guide["remaining-findings"].finding_indexes
    )


def test_plugins_are_not_imported_unless_the_project_enables_them(
    tmp_path: Path, site: Path
) -> None:
    marker = tmp_path / "imported"
    register(
        site,
        "side-effect",
        {"side-effect": "side_effect:plugin"},
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\nplugin = None\n",
    )
    root = project(tmp_path, "docker = false\n")

    report = diagnose(root)

    assert not marker.exists()
    assert all(not check.id.startswith("plugin") for check in report.checks)
    assert "side-effect" in {item.name for item in plugins.installed()}
    assert not marker.exists()


def test_operator_can_disable_all_plugins(
    tmp_path: Path, site: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = tmp_path / "imported"
    register(
        site,
        "side-effect",
        {"side-effect": "side_effect:plugin"},
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\nplugin = None\n",
    )
    monkeypatch.setenv(plugins.DISABLE_VARIABLE, "1")
    report = diagnose(project(tmp_path, 'plugins = ["side-effect"]\n'))
    assert plugin_results(report) == [("warning", "plugins-disabled")]
    assert not marker.exists()


def test_missing_ambiguous_and_invalid_plugins_are_warnings(
    tmp_path: Path, site: Path
) -> None:
    register(site, "first", {"shared": "first:plugin"}, "plugin = None\n")
    register(site, "second", {"shared": "second:plugin"}, "plugin = None\n")
    register(site, "broken", {"broken": "broken:plugin"}, "raise RuntimeError()\n")
    register(
        site,
        "future",
        {"future": "future:plugin"},
        """
        from repodoctor.plugins import Plugin
        plugin = Plugin(title="Future", check=lambda context: [], api_version=2)
        """,
    )
    register(site, "plain", {"plain": "plain:plugin"}, "plugin = object()\n")
    root = project(
        tmp_path, 'plugins = ["absent", "shared", "broken", "future", "plain"]\n'
    )

    report = diagnose(root)

    assert plugin_results(report) == [
        ("warning", "plugin-missing"),
        ("warning", "plugin-ambiguous"),
        ("warning", "plugin-invalid"),
        ("warning", "plugin-invalid"),
        ("warning", "plugin-invalid"),
    ]
    check = next(check for check in report.checks if check.id == "plugins")
    assert check.status == "warning"
    assert all(
        finding.path == "repodoctor.toml"
        for finding in report.findings
        if finding.code.startswith("plugin")
    )


def test_plugin_failures_and_invalid_output_do_not_stop_the_scan(
    tmp_path: Path, site: Path
) -> None:
    register(
        site,
        "flaky",
        {"flaky": "flaky:plugin", "noisy": "flaky:noisy"},
        """
        from repodoctor.plugins import Finding, Plugin

        def flaky(context):
            yield Finding("warning", "first", "Kept before the failure", ".")
            yield Finding("warning", "Bad Code", "Rejected code", ".")
            yield Finding("warning", "absolute", "Rejected path", "/etc/passwd")
            yield Finding("warning", "escape", "Rejected path", "../x")
            yield {"code": "not-a-finding"}
            raise RuntimeError("boom")

        def noisy(context):
            for index in range(500):
                yield Finding("warning", "many", f"Finding {index}", ".")

        plugin = Plugin(title="Flaky", check=flaky)
        noisy = Plugin(title="Noisy", check=noisy)
        """,
    )
    root = project(tmp_path, 'plugins = ["flaky", "noisy"]\n')

    report = diagnose(root)

    results = plugin_results(report)
    assert results[:3] == [
        ("warning", "flaky:first"),
        ("warning", "plugin-failed"),
        ("warning", "plugin-invalid-finding"),
    ]
    assert results.count(("warning", "noisy:many")) == plugins.MAX_FINDINGS
    assert results[-1] == ("warning", "plugin-findings-limited")
    assert "boom" not in json.dumps(report.to_dict())


@pytest.mark.parametrize(
    "config",
    [
        'plugins = "policy"\n',
        'plugins = ["bad name"]\n',
        'plugins = ["policy"]\nplugin_settings = { policy = 1 }\n',
    ],
)
def test_invalid_plugin_settings_are_errors(tmp_path: Path, config: str) -> None:
    report = diagnose(project(tmp_path, config))
    codes = [finding.code for finding in report.findings if "plugin" in finding.code]
    assert codes == ["invalid-plugins-setting"]
    assert all(not check.id.startswith("plugin") for check in report.checks)


def test_cli_lists_plugins_without_running_them(tmp_path: Path, site: Path) -> None:
    register(site, "team-policy", {"policy": "team_policy:plugin"}, POLICY)
    root = project(tmp_path, 'plugins = ["policy", "absent"]\n')

    result = CliRunner().invoke(app, ["plugins", str(root), "--json"])

    assert result.exit_code == 0
    assert json.loads(result.output) == {
        "installed": [
            {
                "name": "policy",
                "package": "team-policy",
                "version": "1.0",
                "enabled": True,
            }
        ],
        "missing": ["absent"],
    }
    text = CliRunner().invoke(app, ["plugins", str(root)])
    assert "policy" in text.output and "absent" in text.output


@pytest.mark.parametrize(
    "files,settings,expected",
    [
        ({}, "", [("warning", "codeowners:missing-codeowners")]),
        (
            {".github/CODEOWNERS": "# owners\n\n"},
            'severity = "error"',
            [("error", "codeowners:empty-codeowners")],
        ),
        ({"CODEOWNERS": "* @org/team\n"}, "", []),
    ],
)
def test_example_codeowners_plugin(
    tmp_path: Path,
    site: Path,
    monkeypatch: pytest.MonkeyPatch,
    files: dict[str, str],
    settings: str,
    expected: list[tuple[str, str]],
) -> None:
    monkeypatch.syspath_prepend(str(EXAMPLE))
    register(
        site, "repodoctor-codeowners", {"codeowners": "repodoctor_codeowners:plugin"}
    )
    root = project(
        tmp_path,
        f'plugins = ["codeowners"]\n[plugin_settings.codeowners]\n{settings}\n',
    )
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content)

    report = diagnose(root)

    assert plugin_results(report) == expected
    check = next(check for check in report.checks if check.id == "plugin:codeowners")
    assert check.title == "Code owners"
