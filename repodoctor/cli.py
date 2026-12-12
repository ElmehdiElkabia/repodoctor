"""RepoDoctor's Typer commands and Rich terminal reports."""

import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .diagnostics import diagnose
from .models import Report
from .project import read_file, validate_root
from .repair_plans import Change, build_plan, prepare_edit
from .repairs import RepairRun, apply, history, rollback, rollback_preview
from .snapshot_diff import compare
from .snapshot_models import SnapshotError, parse_snapshot
from .snapshots import capture, encode_snapshot

app = typer.Typer(
    no_args_is_help=True, add_completion=False, pretty_exceptions_show_locals=False
)
ProjectPath = Annotated[Path, typer.Argument(help="Path to the repository directory")]


def _scan(path: Path, *, as_json: bool, explain: bool = False) -> None:
    try:
        report = diagnose(path)
    except (OSError, RuntimeError) as error:
        if as_json:
            typer.echo(json.dumps({"error": str(error)}), err=True)
        else:
            Console(stderr=True).print(
                Text(f"repodoctor: {_display_path(str(error))}", style="red")
            )
        raise typer.Exit(2) from None
    if as_json:
        typer.echo(json.dumps(report.to_dict(), indent=2))
    else:
        _render(report, explain)
    if report.has_errors:
        raise typer.Exit(1)


def _display_path(path: str) -> str:
    return "".join(char if char.isprintable() else "?" for char in path)


def _render(report: Report, explain: bool) -> None:
    console = Console()
    projects = ", ".join(
        {"python": "Python", "node": "Node.js"}[kind] for kind in report.projects
    )
    console.print(
        Panel(
            Text(
                f"{_display_path(str(report.root))}\n{projects or 'No project detected'}"
            ),
            title="RepoDoctor",
        )
    )
    if report.findings:
        table = Table(show_header=True, expand=True)
        table.add_column("Severity", no_wrap=True)
        table.add_column("Finding")
        table.add_column("Location")
        if explain:
            table.add_column("Recommended action")
        for finding in report.findings:
            location = (
                f"{finding.path}:{finding.line}"
                if finding.line is not None
                else finding.path
            )
            row = [
                Text(
                    finding.severity.upper(),
                    style="red" if finding.severity == "error" else "yellow",
                ),
                Text(f"{finding.message}\n{finding.code}"),
                Text(_display_path(location)),
            ]
            if explain:
                row.append(Text(finding.recommendation))
            table.add_row(*row)
        console.print(table)
    errors = sum(finding.severity == "error" for finding in report.findings)
    warnings = len(report.findings) - errors
    console.print(
        f"Checked {report.files_checked} Python file(s), {errors} error(s), {warnings} warning(s)."
    )
    if report.findings and not explain:
        console.print(
            "Run repodoctor explain with the same path to see recommended actions."
        )


@app.command()
def scan(
    path: ProjectPath = Path("."),
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Scan a repository and report any issues."""
    _scan(path, as_json=json_output)


@app.command()
def explain(path: ProjectPath = Path(".")) -> None:
    """Scan a repository and show how to address each issue."""
    _scan(path, as_json=False, explain=True)


def _preview(console: Console, changes: Sequence[Change]) -> None:
    for change in changes:
        console.print(Text(f"  Line {change.line}", style="dim"))
        console.print(Text(f"  - {change.before}", style="red"))
        console.print(Text(f"  + {change.after}", style="green"))


def _repair_result(console: Console, run: RepairRun) -> None:
    summary = f"{run.timestamp} · {run.id} · {run.status} · {run.path}"
    console.print(Text(summary, style="bold"))
    console.print(Text(run.message))
    if run.errors is not None:
        console.print(
            Text(f"Rescan found {run.errors} error(s) and {run.warnings} warning(s).")
        )
    if run.operation == "apply" and run.status in {"applied", "pending"}:
        console.print(Text(f"Rollback command: repodoctor fix --rollback {run.id}"))


@app.command()
def fix(
    path: ProjectPath = Path("."),
    dry_run: Annotated[
        bool, typer.Option(help="Preview the plan without changing files")
    ] = False,
    interactive: Annotated[
        bool, typer.Option(help="Prompt before applying an allowlisted repair")
    ] = False,
    show_history: Annotated[
        bool, typer.Option("--history", help="Show saved repair results")
    ] = False,
    rollback_id: Annotated[
        str | None,
        typer.Option(
            "--rollback", help="Preview and approve restoring a repair backup"
        ),
    ] = None,
) -> None:
    """Plan, approve, or roll back a repair. Defaults to a dry run."""
    if sum((dry_run, interactive, show_history, rollback_id is not None)) > 1:
        raise typer.BadParameter(
            "Choose one of --dry-run, --interactive, --history, or --rollback."
        )
    console = Console()
    try:
        root = validate_root(path)
        if show_history:
            runs = history(root)
            for previous in runs:
                _repair_result(console, previous)
            if not runs:
                console.print("No repair executions recorded.")
            return
        if rollback_id is not None:
            previous = rollback_preview(root, rollback_id)
            console.print(Text(f"Restore backup for {previous.path}"))
            console.print("Risk: low. The current file must match the applied repair.")
            console.print(Text(f"Command: repodoctor fix --rollback {rollback_id}"))
            _preview(
                console,
                [
                    Change(item.line, item.after, item.before)
                    for item in previous.changes
                ],
            )
            if not typer.confirm("Restore this backup?", default=False):
                console.print("Rollback declined.")
                return
            run, report = rollback(root, rollback_id, approved=True)
        else:
            report = diagnose(root)
            edit = prepare_edit(report)
            plan = build_plan(report, edit)
            console.print(
                Text(f"Repair plan for {_display_path(str(root))}", style="bold")
            )
            if not plan:
                console.print("No repair actions available.")
            for action in plan:
                console.print(Text(f"{action.path} · {action.risk}", style="bold"))
                console.print(Text(action.purpose))
                for index in action.finding_indexes:
                    console.print(Text(f"  Finding: {report.findings[index].message}"))
                for prerequisite in action.prerequisites:
                    console.print(Text(f"  Prerequisite: {prerequisite}"))
                if action.command:
                    console.print(Text(f"  Command: {action.command}"))
                else:
                    console.print("  Manual action")
                _preview(console, action.changes)
            if not interactive or edit is None:
                return
            if not typer.confirm(
                f"Apply the previewed edit to {edit.action.path}?", default=False
            ):
                console.print("Repair declined.")
                return
            run, report = apply(root, edit, approved=True)
        _repair_result(console, run)
        if report is not None:
            _render(report, explain=False)
    except (OSError, RuntimeError, ValueError) as error:
        Console(stderr=True).print(
            Text(f"repodoctor: {_display_path(str(error))}", style="red")
        )
        raise typer.Exit(2) from None
    if run.status == "failed" or report is None:
        raise typer.Exit(1)


@app.command()
def snapshot(
    path: ProjectPath = Path("."),
    output: Annotated[
        Path, typer.Option("--output", "-o", help="Create a new snapshot JSON file")
    ] = Path("environment.json"),
) -> None:
    """Export a sanitized environment snapshot."""
    try:
        data = encode_snapshot(capture(path))
        with output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(data)
    except (OSError, RuntimeError, SnapshotError) as error:
        Console(stderr=True).print(
            Text(f"repodoctor: {_display_path(str(error))}", style="red")
        )
        raise typer.Exit(2) from None
    Console().print(Text(f"Snapshot written to {_display_path(str(output))}."))


@app.command()
def diff(
    baseline: Annotated[Path, typer.Argument(help="Baseline snapshot JSON")],
    candidate: Annotated[Path, typer.Argument(help="Candidate snapshot JSON")],
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Compare two snapshots without probing either environment."""
    snapshots = []
    for name, path in (("Baseline", baseline), ("Candidate", candidate)):
        try:
            snapshots.append(parse_snapshot(read_file(path)))
        except (OSError, SnapshotError) as error:
            Console(stderr=True).print(
                Text(f"{name}: {_display_path(str(error))}", style="red")
            )
            raise typer.Exit(2) from None
    rows = compare(*snapshots)
    if json_output:
        typer.echo(json.dumps([asdict(row) for row in rows], indent=2))
        return
    table = Table(
        "Relevance", "Observation", "Baseline", "Candidate", "Explanation and next step"
    )
    for row in rows:
        if row.relevance != "same":
            detail = row.explanation
            if row.action:
                detail += f"\n{row.action}"
            table.add_row(
                Text(
                    {
                        "impact": "Potential impact",
                        "review": "Review",
                        "context": "Context",
                    }[row.relevance]
                ),
                Text(f"{row.category} · {row.name}"),
                Text(row.baseline),
                Text(row.candidate),
                Text(detail),
            )
    console = Console()
    if table.row_count:
        console.print(table)
    else:
        console.print("The snapshots contain no differing observations.")


@app.command()
def dashboard(
    path: ProjectPath = Path("."),
    port: Annotated[
        int, typer.Option(min=1024, max=65535, help="Local HTTP port")
    ] = 8765,
    assets: Annotated[
        Path | None, typer.Option(help="Directory containing the exported dashboard")
    ] = None,
    api_only: Annotated[
        bool, typer.Option(help="Serve only the local HTTP API")
    ] = False,
) -> None:
    """Serve the dashboard and API on 127.0.0.1."""
    try:
        import uvicorn

        from .api import create_app
    except ImportError:
        typer.echo(
            "Install the dashboard extra with pip install 'repodoctor[dashboard]'.",
            err=True,
        )
        raise typer.Exit(2) from None

    try:
        root = validate_root(path)
        if not api_only:
            if assets is None:
                assets = (
                    Path(__file__).resolve().parents[1] / "apps" / "dashboard" / "out"
                )
            assets = validate_root(assets)
            if not (assets / "index.html").is_file():
                raise FileNotFoundError("Dashboard export is missing index.html")
    except (OSError, RuntimeError) as error:
        typer.echo(f"Could not start dashboard: {_display_path(str(error))}", err=True)
        if not api_only:
            typer.echo(
                "Build apps/dashboard with npm run build or use --api-only.", err=True
            )
        raise typer.Exit(2) from None

    server = create_app(root, None if api_only else assets)
    uvicorn.run(server, host="127.0.0.1", port=port, proxy_headers=False)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    # Support the original "repodoctor [PATH] [--json]" invocation.
    if not args or args[0] not in {
        "scan",
        "explain",
        "fix",
        "snapshot",
        "diff",
        "dashboard",
        "--help",
        "-h",
    }:
        args.insert(0, "scan")
    if args == ["-h"]:
        args = ["--help"]
    try:
        app(args=args, prog_name="repodoctor")
    except SystemExit as error:
        return error.code if isinstance(error.code, int) else 1
    return 0
