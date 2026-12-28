"""RepoDoctor's Typer commands and Rich terminal reports."""

import json
import sqlite3
import sys
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Column, Table
from rich.text import Text

from . import environment_history
from .diagnostics import diagnose
from .health import badge_svg, build_card, card_markdown, card_svg
from .labs import EXPERIMENTS
from .models import Finding, Report
from .monitor import MAX_ENTRIES, Event
from .monitor import watch as monitor_watch
from .onboarding import to_markdown
from .onboarding_models import PHASES
from .plugins import installed
from .project import load_project, read_file, validate_root
from .pull_request import BaseReportError, compare_reports, read_base
from .pull_request import to_markdown as pr_markdown
from .repair_plans import Change, build_plan, prepare_edit
from .repairs import RepairRun, apply, rollback, rollback_preview
from .repairs import history as repair_history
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
    _render_labs(console, report, explain)


_LAB_STYLES = {
    "passed": ("PASS", "green"),
    "warning": ("WARN", "yellow"),
    "failed": ("FAIL", "red"),
    "skipped": ("SKIP", "dim"),
}


def _render_labs(console: Console, report: Report, explain: bool) -> None:
    labs = report.labs
    if not labs.enabled and not labs.notices:
        return
    console.print()
    console.print(
        Text(
            "Labs (experimental, not counted in the results or exit code)", style="bold"
        )
    )
    for result in labs.experiments:
        label, style = _LAB_STYLES[result.status]
        console.print(Text.assemble((f"{label} ", style), result.title))
        for finding in result.findings:
            line = Text.assemble(
                (
                    "  " + finding.severity.upper() + " ",
                    "red" if finding.severity == "error" else "yellow",
                ),
                f"{finding.message} ({_display_path(finding.path)}, {finding.code})",
            )
            console.print(line)
            if explain:
                console.print(Text(f"    {finding.recommendation}"))
        for note in result.notes:
            console.print(Text(f"  {note}", style="dim"))
    for notice in labs.notices:
        console.print(Text(notice, style="yellow"))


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


_STEP_STYLES = {
    "done": ("DONE", "green"),
    "action": ("TODO", "red"),
    "review": ("CHECK", "yellow"),
}


@app.command()
def onboard(
    path: ProjectPath = Path("."),
    json_output: Annotated[bool, typer.Option("--json")] = False,
    markdown: Annotated[
        bool,
        typer.Option(
            "--markdown", help="Print a shareable checklist without local results"
        ),
    ] = False,
) -> None:
    """Show an ordered setup checklist for a fresh clone."""
    if json_output and markdown:
        typer.echo("Choose either --json or --markdown.", err=True)
        raise typer.Exit(2)
    try:
        report = diagnose(path)
    except (OSError, RuntimeError) as error:
        typer.echo(f"repodoctor: {_display_path(str(error))}", err=True)
        raise typer.Exit(2) from None
    if json_output:
        data = report.to_dict()
        payload = {
            "root": data["root"],
            "findings": data["findings"],
            **data["onboarding"],
        }
        typer.echo(json.dumps(payload, indent=2))
        return
    if markdown:
        typer.echo(to_markdown(report.onboarding, report.root.name), nl=False)
        return
    console = Console()
    console.print(
        Panel(Text(_display_path(str(report.root))), title="RepoDoctor onboarding")
    )
    number = 0
    for phase, title in PHASES.items():
        steps = [step for step in report.onboarding.steps if step.phase == phase]
        if not steps:
            continue
        console.print(Text(title, style="bold"))
        for step in steps:
            number += 1
            label, style = _STEP_STYLES[step.status]
            line = Text(f"{number:>2}. ")
            line.append(f"{label:<5}", style=style)
            line.append(f" {step.title}")
            console.print(line)
            console.print(Text(f"      {step.detail}"))
            for command in step.commands:
                console.print(Text(f"      $ {command}", style="cyan"))
            for index in step.finding_indexes:
                finding = report.findings[index]
                console.print(
                    Text(
                        f"      {finding.severity.upper()}: {finding.message}",
                        style="red" if finding.severity == "error" else "yellow",
                    )
                )
    pending = sum(step.status == "action" for step in report.onboarding.steps)
    console.print(
        f"{pending} step(s) need action. DONE and TODO reflect this machine; "
        "CHECK steps need manual confirmation."
    )


@app.command("plugins")
def list_plugins(
    path: ProjectPath = Path("."),
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """List installed plugins and the ones this project enables."""
    try:
        project = load_project(validate_root(path))
    except (OSError, RuntimeError) as error:
        typer.echo(f"repodoctor: {_display_path(str(error))}", err=True)
        raise typer.Exit(2) from None
    found = installed()
    names = {item.name for item in found}
    rows = [
        {
            "name": item.name,
            "package": item.distribution,
            "version": item.version,
            "enabled": item.name in project.plugins,
        }
        for item in found
    ]
    missing = [name for name in project.plugins if name not in names]
    if json_output:
        typer.echo(json.dumps({"installed": rows, "missing": missing}, indent=2))
        return
    console = Console()
    if rows:
        table = Table("Plugin", "Package", "Enabled for project")
        for row in rows:
            package = f"{row['package'] or 'unknown'} {row['version'] or ''}".strip()
            table.add_row(
                Text(str(row["name"])),
                Text(package),
                Text("yes" if row["enabled"] else "no"),
            )
        console.print(table)
    else:
        console.print("No RepoDoctor plugins are installed.")
    for name in missing:
        console.print(Text(f"Enabled but not installed: {name}", style="yellow"))
    console.print(
        f"Enable plugins with plugins = [...] in {project.config_path}. "
        "Plugins run with your permissions."
    )


@app.command("labs")
def list_labs(
    path: ProjectPath = Path("."),
    json_output: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """List experimental checks and the ones this project enables."""
    try:
        project = load_project(validate_root(path))
    except (OSError, RuntimeError) as error:
        typer.echo(f"repodoctor: {_display_path(str(error))}", err=True)
        raise typer.Exit(2) from None
    rows = [
        {
            "id": experiment.id,
            "title": experiment.title,
            "description": experiment.description,
            "enabled": experiment.id in project.labs,
        }
        for experiment in EXPERIMENTS.values()
    ]
    unknown = [name for name in project.labs if name not in EXPERIMENTS]
    if json_output:
        typer.echo(
            json.dumps(
                {
                    "experiments": rows,
                    "unknown": unknown,
                    "notices": list(project.lab_notices),
                },
                indent=2,
            )
        )
        return
    console = Console()
    table = Table("Experiment", "What it checks", "Enabled for project")
    for row in rows:
        table.add_row(
            Text(str(row["id"])),
            Text(str(row["description"])),
            Text("yes" if row["enabled"] else "no"),
        )
    console.print(table)
    for name in unknown:
        console.print(
            Text(f"Unknown experiment in configuration: {name}", style="yellow")
        )
    for notice in project.lab_notices:
        console.print(Text(notice, style="yellow"))
    console.print(
        f"Enable experiments with labs = [...] in {project.config_path}. Their "
        "results appear in a separate Labs section and never change exit codes."
    )


class CardFormat(str, Enum):
    card = "card"
    badge = "badge"
    markdown = "markdown"
    json = "json"


@app.command()
def card(
    path: ProjectPath = Path("."),
    output_format: Annotated[
        CardFormat,
        typer.Option("--format", help="Card SVG, badge SVG, Markdown, or JSON"),
    ] = CardFormat.card,
    label: Annotated[
        str, typer.Option(help="Left-hand badge text, up to 24 characters")
    ] = "setup",
    dated: Annotated[
        bool, typer.Option("--date/--no-date", help="Include today's UTC date")
    ] = True,
) -> None:
    """Print a shareable health card without paths, names, or values."""
    if not 0 < len(label) <= 24 or not label.isprintable():
        typer.echo("Use a printable badge label of 1 to 24 characters.", err=True)
        raise typer.Exit(2)
    try:
        report = diagnose(path)
    except (OSError, RuntimeError) as error:
        typer.echo(f"repodoctor: {_display_path(str(error))}", err=True)
        raise typer.Exit(2) from None
    health = build_card(report, datetime.now(UTC).date() if dated else None)
    if output_format is CardFormat.badge:
        rendered = badge_svg(health, label)
    elif output_format is CardFormat.markdown:
        rendered = card_markdown(health)
    elif output_format is CardFormat.json:
        rendered = json.dumps(health.to_dict(), indent=2) + "\n"
    else:
        rendered = card_svg(health)
    typer.echo(rendered, nl=False)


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
            runs = repair_history(root)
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
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Export to a new JSON file instead of recording history",
        ),
    ] = None,
) -> None:
    """Record a local environment checkpoint or export a sanitized snapshot."""
    try:
        if output is None:
            checkpoint = environment_history.capture_checkpoint(path)
            typer.echo(
                f"Checkpoint #{checkpoint.id} · {checkpoint.health} · {checkpoint.last_seen_at}"
            )
        else:
            data = encode_snapshot(capture(path))
            with output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(data)
            Console().print(Text(f"Snapshot written to {_display_path(str(output))}."))
    except (OSError, RuntimeError, SnapshotError, sqlite3.Error) as error:
        _snapshot_error(error)


def _snapshot_error(error: Exception) -> None:
    Console(stderr=True).print(
        Text(f"repodoctor: {_display_path(str(error))}", style="red")
    )
    raise typer.Exit(2) from None


class FailOn(str, Enum):
    error = "error"
    warning = "warning"
    never = "never"


@app.command("pr")
def pull_request(
    path: ProjectPath = Path("."),
    base: Annotated[
        Path,
        typer.Option(
            help="Saved repodoctor scan --json report from the base branch",
            dir_okay=False,
        ),
    ] = Path("repodoctor-base.json"),
    markdown: Annotated[
        bool, typer.Option("--markdown", help="Print a pull request comment")
    ] = False,
    json_output: Annotated[bool, typer.Option("--json")] = False,
    fail_on: Annotated[
        FailOn,
        typer.Option(
            help="Exit with 1 when the branch introduces errors, any findings, or never"
        ),
    ] = FailOn.error,
) -> None:
    """Compare the current scan with a saved base branch report."""
    if markdown and json_output:
        typer.echo("Choose either --json or --markdown.", err=True)
        raise typer.Exit(2)
    try:
        saved = read_base(base)
        report = diagnose(path)
    except BaseReportError as error:
        typer.echo(f"repodoctor: {error}", err=True)
        raise typer.Exit(2) from None
    except (OSError, RuntimeError) as error:
        typer.echo(f"repodoctor: {_display_path(str(error))}", err=True)
        raise typer.Exit(2) from None
    comparison = compare_reports(saved, report)
    if json_output:
        typer.echo(json.dumps(comparison.to_dict(), indent=2))
    elif markdown:
        typer.echo(pr_markdown(comparison), nl=False)
    else:
        console = Console(highlight=False, soft_wrap=True)
        styles = {
            "regressed": "bold red",
            "changed": "bold yellow",
            "improved": "bold green",
            "unchanged": "bold",
        }
        console.print(
            Text(
                f"Setup check: {comparison.outcome.upper()}",
                style=styles[comparison.outcome],
            )
        )
        console.print(
            f"Errors {comparison.base_errors} -> {comparison.errors}, "
            f"warnings {comparison.base_warnings} -> {comparison.warnings}; "
            f"{len(comparison.introduced)} introduced, "
            f"{len(comparison.resolved)} resolved, {comparison.unchanged} unchanged."
        )
        for finding in comparison.introduced:
            console.print(_finding_line("+", finding))
        for finding in comparison.resolved:
            console.print(_finding_line("-", finding))
        for change in comparison.checks:
            console.print(
                Text(
                    _display_path(
                        f"    {change.title}: {change.base or 'not run'} -> "
                        f"{change.current or 'not run'}"
                    )
                )
            )
    if comparison.fails(fail_on.value):
        raise typer.Exit(1)


def _finding_line(sign: str, finding: Finding) -> Text:
    style = "red" if finding.severity == "error" else "yellow"
    if sign == "-":
        style = "green"
    location = finding.path + (f":{finding.line}" if finding.line else "")
    return Text(
        _display_path(
            f"    {sign} {finding.severity.upper()} {finding.code}: "
            f"{finding.message} ({location})"
        ),
        style=style,
    )


def _render_event(console: Console, event: Event) -> None:
    stamp = datetime.fromisoformat(event.time).astimezone().strftime("%H:%M:%S")
    totals = (
        f"{event.errors} error{'' if event.errors == 1 else 's'}, "
        f"{event.warnings} warning{'' if event.warnings == 1 else 's'}"
    )
    if event.kind == "baseline":
        console.print(
            Text(
                _display_path(f"[{stamp}] Watching {event.report.root}: {totals}. ")
                + "Press Ctrl+C to stop."
            )
        )
        if event.watch_limited:
            console.print(
                Text(
                    f"    File watching covers the first {MAX_ENTRIES} entries; "
                    "interval rescans still cover the whole repository.",
                    style="yellow",
                )
            )
    else:
        cause = "Files changed" if event.trigger == "files" else "Rescan"
        line = Text(f"[{stamp}] {cause}: ")
        if event.regression:
            line.append("REGRESSION ", style="bold red")
        elif not event.errors:
            line.append("NO ERRORS ", style="bold green")
        line.append(
            f"{len(event.added)} new, {len(event.resolved)} resolved. Now {totals}."
        )
        console.print(line)
        for finding in event.added:
            console.print(_finding_line("+", finding))
        for finding in event.resolved:
            console.print(_finding_line("-", finding))
    if event.checkpoint is not None and event.checkpoint_reused:
        console.print(
            Text(f"    Environment unchanged since checkpoint {event.checkpoint}.")
        )
    elif event.checkpoint is not None:
        console.print(Text(f"    Checkpoint {event.checkpoint} recorded."))
    if event.checkpoint_error:
        console.print(Text(f"    {event.checkpoint_error}", style="yellow"))


@app.command()
def watch(
    path: ProjectPath = Path("."),
    interval: Annotated[
        float,
        typer.Option(min=0.5, max=3600, help="Seconds between file checks"),
    ] = 2.0,
    rescan: Annotated[
        float,
        typer.Option(
            min=0,
            max=86400,
            help="Also rescan this often in seconds to catch runtime, service, "
            "and port changes; 0 turns it off",
        ),
    ] = 60.0,
    record: Annotated[
        bool,
        typer.Option(
            help="Record an environment history checkpoint for each changed result"
        ),
    ] = False,
    count: Annotated[
        int | None,
        typer.Option(min=1, help="Stop after this many scans, including the first"),
    ] = None,
    json_output: Annotated[
        bool, typer.Option("--json", help="Print one JSON event per line")
    ] = False,
) -> None:
    """Rescan when files change and report new and resolved findings."""
    if 0 < rescan < interval:
        typer.echo("Use a --rescan of 0 or at least --interval.", err=True)
        raise typer.Exit(2)
    console = Console(highlight=False, soft_wrap=True)
    last: Event | None = None
    try:
        for event in monitor_watch(
            path, interval=interval, rescan=rescan, record=record, max_scans=count
        ):
            last = event
            if json_output:
                typer.echo(json.dumps(event.to_dict()))
            else:
                _render_event(console, event)
    except KeyboardInterrupt:
        if not json_output:
            console.print("Stopped watching.")
        return
    except (OSError, RuntimeError) as error:
        typer.echo(f"repodoctor: {_display_path(str(error))}", err=True)
        raise typer.Exit(2) from None
    if last is not None and last.report.has_errors:
        raise typer.Exit(1)


@app.command()
def history(
    path: ProjectPath = Path("."),
    before: Annotated[
        int | None,
        typer.Option(
            min=1,
            max=environment_history.MAX_ID,
            help="List checkpoints older than this ID",
        ),
    ] = None,
    keep: Annotated[
        int | None,
        typer.Option(
            min=1,
            max=environment_history.MAX_RETENTION,
            help="Keep at most this many checkpoints and prune older entries",
        ),
    ] = None,
    delete_id: Annotated[
        int | None,
        typer.Option(
            "--delete",
            min=1,
            max=environment_history.MAX_ID,
            help="Delete one checkpoint by ID",
        ),
    ] = None,
    clear: Annotated[
        bool, typer.Option(help="Delete all checkpoints for this checkout")
    ] = False,
    export: Annotated[
        Path | None, typer.Option(help="Write sanitized history to a new JSON file")
    ] = None,
    yes: Annotated[
        bool, typer.Option("--yes", help="Confirm deletion or a retention change")
    ] = False,
) -> None:
    """List and manage the environment checkpoints for a checkout."""
    operations = (
        before is not None,
        keep is not None,
        delete_id is not None,
        clear,
        export is not None,
    )
    if sum(operations) > 1:
        raise typer.BadParameter("Select one history operation.")
    if yes and keep is None and delete_id is None and not clear:
        raise typer.BadParameter("--yes requires --keep, --delete, or --clear.")
    try:
        root = validate_root(path)
        if keep is not None:
            if yes or typer.confirm(
                f"Keep the newest {keep} checkpoints and prune any older ones?",
                default=False,
            ):
                environment_history.set_retention(root, keep)
                typer.echo(f"Retention set to {keep} checkpoints.")
            return
        if delete_id is not None or clear:
            target = (
                f"checkpoint #{delete_id}"
                if delete_id is not None
                else "all checkpoints for this checkout"
            )
            if yes or typer.confirm(f"Delete {target}?", default=False):
                count = environment_history.delete(root, delete_id)
                typer.echo(f"Deleted {count} checkpoint(s).")
            return
        if export is not None:
            with export.open("x", encoding="utf-8", newline="\n") as stream:
                environment_history.export_history(root, stream)
            Console().print(Text(f"History exported to {_display_path(str(export))}."))
            return
        page = environment_history.timeline(root, before=before)
    except (OSError, RuntimeError, SnapshotError, sqlite3.Error) as error:
        _snapshot_error(error)
        return
    console = Console()
    if page.entries:
        table = Table(
            "ID",
            "Captured (UTC)",
            "Last observed (UTC)",
            "Commit",
            Column("Health", no_wrap=True),
            "Drift",
        )
        for entry in page.entries:
            item = entry.checkpoint
            status = (
                "Healthy → failed" if entry.regression else item.health.capitalize()
            )
            table.add_row(
                str(item.id),
                item.captured_at[:19].replace("T", " "),
                item.last_seen_at[:19].replace("T", " "),
                item.git_commit[:12] if item.git_commit else "—",
                Text(status, style="red" if item.health == "failed" else ""),
                ", ".join(entry.drift) or "—",
            )
        console.print(table)
        if page.next_before is not None:
            console.print(
                Text(f"Use --before {page.next_before} to view older checkpoints.")
            )
    else:
        console.print(
            "No checkpoints on this page. Run repodoctor snapshot to capture one."
        )
    console.print(Text(f"Retention: {page.retention} checkpoints."))


@app.command()
def diff(
    baseline: Annotated[
        Path | None, typer.Argument(help="Baseline snapshot JSON")
    ] = None,
    candidate: Annotated[
        Path | None, typer.Argument(help="Candidate snapshot JSON")
    ] = None,
    json_output: Annotated[bool, typer.Option("--json")] = False,
    previous: Annotated[
        bool, typer.Option(help="Compare the two most recent local checkpoints")
    ] = False,
    from_id: Annotated[
        int | None, typer.Option("--from", min=1, max=environment_history.MAX_ID)
    ] = None,
    to_id: Annotated[
        int | None, typer.Option("--to", min=1, max=environment_history.MAX_ID)
    ] = None,
    path: Annotated[
        Path, typer.Option("--path", help="Repository for local history comparisons")
    ] = Path("."),
) -> None:
    """Compare two snapshot files or two local checkpoints."""
    historical = previous or from_id is not None or to_id is not None
    if historical:
        if (
            baseline is not None
            or candidate is not None
            or (previous and (from_id is not None or to_id is not None))
            or (not previous and (from_id is None or to_id is None))
        ):
            raise typer.BadParameter(
                "Use two files, --previous, or both --from and --to."
            )
        try:
            ids = (
                (from_id, to_id) if from_id is not None and to_id is not None else None
            )
            comparison = environment_history.compare_checkpoints(
                validate_root(path), ids
            )
        except (OSError, RuntimeError, SnapshotError, sqlite3.Error) as error:
            _snapshot_error(error)
            return
        if json_output:
            typer.echo(json.dumps(comparison.to_dict(), indent=2))
            return
        typer.echo(
            f"Checkpoint #{comparison.baseline.id} ({comparison.baseline.health}) → #{comparison.candidate.id} ({comparison.candidate.health})"
        )
        if comparison.regression:
            typer.echo("Observed transition from healthy to failed.")
        if comparison.transition.rows:
            typer.echo(
                "Changes in this interval can guide investigation. Timing alone does not establish the cause."
            )
        rows = comparison.transition.rows
    else:
        if baseline is None or candidate is None:
            raise typer.BadParameter(
                "Provide two snapshot files, --previous, or both --from and --to."
            )
        snapshots = []
        for name, filename in (("Baseline", baseline), ("Candidate", candidate)):
            try:
                snapshots.append(parse_snapshot(read_file(filename)))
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


def dashboard_assets() -> Path:
    """Prefer a checkout's fresh build, then the copy bundled in the wheel."""
    package = Path(__file__).resolve().parent
    checkout = package.parent / "apps" / "dashboard" / "out"
    if (checkout / "index.html").is_file():
        return checkout
    return package / "_dashboard"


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
            "Install the dashboard extra with pip install 'repodoctor-local[dashboard]'.",
            err=True,
        )
        raise typer.Exit(2) from None

    try:
        root = validate_root(path)
        if not api_only:
            if assets is None:
                assets = dashboard_assets()
            assets = validate_root(assets)
            if not (assets / "index.html").is_file():
                raise FileNotFoundError("Dashboard export is missing index.html")
    except (OSError, RuntimeError) as error:
        typer.echo(f"Could not start dashboard: {_display_path(str(error))}", err=True)
        if not api_only:
            typer.echo(
                "This installation has no dashboard build. Install "
                "repodoctor-local[dashboard] from PyPI, build apps/dashboard with "
                "npm run build in a checkout, or use --api-only.",
                err=True,
            )
        raise typer.Exit(2) from None

    server = create_app(root, None if api_only else assets)
    uvicorn.run(server, host="127.0.0.1", port=port, proxy_headers=False)


@app.command()
def mcp(path: ProjectPath = Path(".")) -> None:
    """Serve read-only diagnostics to AI agents over MCP on stdio."""
    try:
        from .mcp_server import create_server
    except ImportError:
        typer.echo(
            "Install the MCP extra with pip install 'repodoctor-local[mcp]'.", err=True
        )
        raise typer.Exit(2) from None
    try:
        server = create_server(path)
    except (OSError, RuntimeError) as error:
        typer.echo(f"Could not start MCP server: {_display_path(str(error))}", err=True)
        raise typer.Exit(2) from None
    server.run("stdio")


@app.command()
def tui(
    path: ProjectPath = Path("."),
    interval: Annotated[
        float,
        typer.Option(
            min=0.5, max=3600, help="Seconds between file checks in watch mode"
        ),
    ] = 2.0,
) -> None:
    """Browse findings, onboarding steps, and repair plans interactively."""
    try:
        from .tui import RepoDoctorApp
    except ImportError:
        typer.echo(
            "Install the TUI extra with pip install 'repodoctor-local[tui]'.", err=True
        )
        raise typer.Exit(2) from None
    try:
        interface = RepoDoctorApp(path, watch_interval=interval)
    except (OSError, RuntimeError) as error:
        typer.echo(f"repodoctor: {_display_path(str(error))}", err=True)
        raise typer.Exit(2) from None
    interface.run()


# Subcommands; anything else is treated as a path for the original
# "repodoctor [PATH] [--json]" form. tests/test_labs.py keeps this in sync.
COMMANDS = frozenset(
    {
        "scan",
        "explain",
        "onboard",
        "card",
        "watch",
        "pr",
        "tui",
        "plugins",
        "labs",
        "fix",
        "snapshot",
        "history",
        "diff",
        "dashboard",
        "mcp",
    }
)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    # Support the original "repodoctor [PATH] [--json]" invocation.
    if not args or args[0] not in COMMANDS | {"--help", "-h"}:
        args.insert(0, "scan")
    if args == ["-h"]:
        args = ["--help"]
    try:
        app(args=args, prog_name="repodoctor")
    except SystemExit as error:
        return error.code if isinstance(error.code, int) else 1
    return 0
