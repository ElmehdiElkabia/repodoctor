from pathlib import Path

import pytest
from typer.testing import CliRunner

pytest.importorskip("textual")

from rich.console import Console, RenderableType
from textual.widgets import DataTable, Static, TabbedContent

from repodoctor import cli
from repodoctor.cli import app
from repodoctor.diagnostics import diagnose
from repodoctor.models import Finding
from repodoctor.tui import RepoDoctorApp, finding_detail, repairs_view

DEMO = Path(__file__).resolve().parents[1] / "examples" / "dependency-map"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def text(renderable: RenderableType) -> str:
    console = Console(width=200, color_system=None, force_terminal=False)
    with console.capture() as capture:
        console.print(renderable)
    return capture.get()


def static(interface: RepoDoctorApp, selector: str) -> str:
    return text(interface.query_one(selector, Static).content)  # type: ignore[arg-type]


def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname = "sample"\nversion = "1.0"\nrequires-python = ">=3.8"\n'
    )
    (root / "app.py").write_text("print('ok')\n")
    return root


async def settle(interface: RepoDoctorApp, pilot: object) -> None:
    await interface.workers.wait_for_complete()
    await pilot.pause()  # type: ignore[attr-defined]


@pytest.mark.anyio
async def test_browses_checks_findings_onboarding_and_repairs() -> None:
    interface = RepoDoctorApp(DEMO)
    async with interface.run_test(size=(130, 40)) as pilot:
        await settle(interface, pilot)
        checks = interface.query_one("#checks", DataTable)
        findings = interface.query_one("#findings", DataTable)
        report = diagnose(DEMO)
        assert checks.row_count == len(report.checks) + 1
        # Docker availability depends on the machine, so count from the report.
        errors = sum(finding.severity == "error" for finding in report.findings)
        assert findings.row_count == len(report.findings) >= 5
        assert f"{errors} errors, 0 warnings" in static(interface, "#summary")
        assert "watch off" in static(interface, "#summary")

        index = [check.id for check in report.checks].index("node-dependencies")
        await pilot.press(*["down"] * (index + 1))
        await pilot.pause()
        assert interface.selected_check == "node-dependencies"
        assert findings.row_count == 2
        assert "missing-node-dependency" in static(interface, "#detail")

        await pilot.press("tab", "down")
        await pilot.pause()
        assert "react" in static(interface, "#detail")
        await pilot.press("shift+tab", *["up"] * index)
        await pilot.pause()
        assert interface.selected_check == "metadata"
        assert "No findings for this check." in static(interface, "#detail")
        await pilot.press(*["down"] * index, "tab", "down")
        await pilot.pause()
        assert "react" in static(interface, "#detail")

        await pilot.press("2")
        assert interface.query_one("#tabs", TabbedContent).active == "onboarding-tab"
        onboarding = static(interface, "#onboarding")
        assert "TODO  Install Node.js dependencies" in onboarding
        assert "$ docker compose up -d" in onboarding

        await pilot.press("3")
        repairs = static(interface, "#repairs")
        assert "(3 findings)" in repairs
        assert "repodoctor fix --interactive" in repairs


@pytest.mark.anyio
async def test_rescan_and_watch_follow_file_changes(tmp_path: Path) -> None:
    root = project(tmp_path)
    interface = RepoDoctorApp(root, watch_interval=0.5)
    async with interface.run_test(size=(120, 36)) as pilot:
        await settle(interface, pilot)
        assert "0 errors" in static(interface, "#summary")

        (root / "broken.py").write_text("return 1\n")
        await pilot.press("r")
        await settle(interface, pilot)
        summary = static(interface, "#summary")
        assert "1 error," in summary
        assert "1 new, 0 resolved since the last scan" in summary

        await pilot.press("w")
        await settle(interface, pilot)
        assert "watching files" in static(interface, "#summary")
        (root / "broken.py").unlink()
        for _ in range(40):
            await pilot.pause(0.1)
            await interface.workers.wait_for_complete()
            if "0 errors" in static(interface, "#summary"):
                break
        assert "0 errors" in static(interface, "#summary")

        await pilot.press("w")
        await pilot.pause()
        assert "watch off" in static(interface, "#summary")


@pytest.mark.anyio
async def test_selection_survives_rescans_and_resets_when_check_disappears(
    tmp_path: Path,
) -> None:
    root = project(tmp_path)
    (root / "broken.py").write_text("return 1\n")
    interface = RepoDoctorApp(root)
    async with interface.run_test(size=(120, 36)) as pilot:
        await settle(interface, pilot)
        ids = [check.id for check in diagnose(root).checks]
        await pilot.press(*["down"] * (ids.index("python-runtime") + 1))
        await pilot.pause()
        assert interface.selected_check == "python-runtime"
        await pilot.press("r")
        await settle(interface, pilot)
        assert interface.selected_check == "python-runtime"
        (root / "pyproject.toml").unlink()
        await pilot.press("r")
        await settle(interface, pilot)
        assert interface.selected_check == "all"
        assert "missing-metadata" in static(interface, "#detail")


def test_untrusted_text_is_not_parsed_as_markup() -> None:
    finding = Finding("error", "code", "[bold red]boom[/] \x1b[31m", "[link]a.py", 3)
    rendered = text(finding_detail(finding))
    assert "[bold red]boom[/] ?[31m" in rendered
    assert "[link]a.py:3" in rendered


def test_repairs_view_without_actions(tmp_path: Path) -> None:
    rendered = text(repairs_view(diagnose(project(tmp_path))))
    assert "No repairs are planned" in rendered


def test_cli_reports_missing_extra_and_bad_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["tui", str(tmp_path / "absent")]).exit_code == 2

    import builtins

    real_import = builtins.__import__

    def blocked(name: str, *args: object, **kwargs: object) -> object:
        if name == "tui" or name.endswith(".tui") or name == "textual":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(builtins, "__import__", blocked)
    result = runner.invoke(app, ["tui", str(tmp_path)])
    assert result.exit_code == 2
    assert "repodoctor-local[tui]" in result.output


def test_cli_starts_the_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[tuple[Path, float]] = []

    def run(self: RepoDoctorApp) -> None:
        started.append((self.root, self.watch_interval))

    monkeypatch.setattr(RepoDoctorApp, "run", run)
    result = CliRunner().invoke(app, ["tui", str(tmp_path), "--interval", "5"])
    assert result.exit_code == 0
    assert started == [(tmp_path.resolve(), 5.0)]
    assert cli.app is app
