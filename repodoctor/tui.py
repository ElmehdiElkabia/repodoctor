"""Interactive terminal UI over the diagnostic engine.

Requires the optional ``tui`` extra (Textual). The UI is read-only: it
browses findings, onboarding steps, and repair plans, rescans on request or
when files change, and leaves applying repairs to ``repodoctor fix``, which
asks for consent before changing files.
"""

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import ClassVar

from rich.console import Group, RenderableType
from rich.padding import Padding
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.timer import Timer
from textual.widgets import (
    DataTable,
    Footer,
    Header,
    Static,
    TabbedContent,
    TabPane,
)
from textual.worker import get_current_worker

from .diagnostics import diagnose
from .models import Finding, Report, finding_key
from .monitor import fingerprint
from .onboarding_models import PHASES
from .project import validate_root
from .repair_plans import RepairAction, build_plan, prepare_edit

ALL_FINDINGS = "all"
_SEVERITY_STYLES = {"error": "bold red", "warning": "bold yellow"}
_CHECK_STYLES = {
    "passed": ("PASS", "green"),
    "warning": ("WARN", "yellow"),
    "failed": ("FAIL", "red"),
}
_STEP_STYLES = {
    "done": ("DONE", "green"),
    "action": ("TODO", "red"),
    "review": ("CHECK", "yellow"),
}


def _plain(text: str) -> str:
    # Repository paths and messages are data: drop control characters.
    return "".join(char if char.isprintable() else "?" for char in text)


def _location(finding: Finding) -> str:
    return _plain(finding.path + (f":{finding.line}" if finding.line else ""))


def finding_detail(finding: Finding) -> RenderableType:
    title = Text()
    title.append(finding.severity.upper(), style=_SEVERITY_STYLES[finding.severity])
    title.append(f"  {_plain(finding.code)}", style="bold")
    parts: list[RenderableType] = [
        title,
        Text(_plain(finding.message)),
        Text(_location(finding), style="cyan"),
    ]
    if finding.recommendation:
        parts += [
            Text(""),
            Text("How to fix", style="bold"),
            Text(_plain(finding.recommendation)),
        ]
    return Group(*parts)


def onboarding_view(report: Report) -> RenderableType:
    parts: list[RenderableType] = []
    number = 0
    for phase, title in PHASES.items():
        steps = [step for step in report.onboarding.steps if step.phase == phase]
        if not steps:
            continue
        parts.append(Text(title, style="bold underline"))
        for step in steps:
            number += 1
            label, style = _STEP_STYLES[step.status]
            line = Text(f"{number:>2}. ")
            line.append(f"{label:<5}", style=style)
            line.append(f" {_plain(step.title)}")
            parts += [
                line,
                Padding(Text(_plain(step.detail), style="dim"), (0, 0, 0, 10)),
            ]
            parts += [
                Padding(Text(f"$ {_plain(command)}", style="cyan"), (0, 0, 0, 10))
                for command in step.commands
            ]
        parts.append(Text(""))
    if not parts:
        parts.append(Text("No onboarding steps for this project."))
    parts.append(
        Text(
            "DONE and TODO reflect this machine; CHECK steps need manual confirmation.",
            style="dim",
        )
    )
    return Group(*parts)


def repairs_view(report: Report) -> RenderableType:
    # One action per finding repeats identical advice; show each once.
    grouped: dict[tuple[object, ...], tuple[RepairAction, str, int]] = {}
    for action in build_plan(report, prepare_edit(report)):
        path = report.findings[action.finding_indexes[0]].path
        key = (path, replace(action, finding_indexes=()))
        _, _, count = grouped.get(key, (action, path, 0))
        grouped[key] = (action, path, count + len(action.finding_indexes))
    parts: list[RenderableType] = []
    if not grouped:
        parts.append(Text("No repairs are planned for the current findings."))
    for index, (action, path, count) in enumerate(grouped.values(), start=1):
        heading = Text(f"{index}. {_plain(action.purpose)}", style="bold")
        if count > 1:
            heading.append(f"  ({count} findings)", style="dim")
        risk = "low risk" if action.risk == "low" else "requires review"
        parts += [heading, Text(f"   {_plain(path)} · {risk}", style="dim")]
        parts += [
            Text(f"   Before you start: {_plain(item)}")
            for item in action.prerequisites
        ]
        if action.command:
            parts.append(Text(f"   $ {_plain(action.command)}", style="cyan"))
        for change in action.changes:
            parts += [
                Text(f"   Line {change.line}", style="dim"),
                Text(f"   - {_plain(change.before)}", style="red"),
                Text(f"   + {_plain(change.after)}", style="green"),
            ]
        parts.append(Text(""))
    parts.append(
        Text(
            "The terminal UI only previews repairs. Apply allowlisted edits with "
            "repodoctor fix --interactive, which asks before changing files.",
            style="dim",
        )
    )
    return Group(*parts)


class RepoDoctorApp(App[None]):
    """Browse a RepoDoctor report and keep it current."""

    TITLE = "RepoDoctor"
    CSS = """
    #summary { height: auto; padding: 0 1; background: $boost; }
    #checks { width: 38; }
    #findings-pane { width: 1fr; }
    #findings { height: 1fr; }
    #detail { height: auto; max-height: 14; padding: 1; border-top: solid $primary; }
    .page { padding: 1 2; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("r", "rescan", "Rescan"),
        Binding("w", "toggle_watch", "Watch"),
        Binding("1", "show_tab('findings-tab')", "Findings"),
        Binding("2", "show_tab('onboarding-tab')", "Onboarding"),
        Binding("3", "show_tab('repairs-tab')", "Repairs"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, path: str | Path, *, watch_interval: float = 2.0) -> None:
        super().__init__()
        self.root = validate_root(path)
        self.watch_interval = watch_interval
        self.report: Report | None = None
        self.selected_check = ALL_FINDINGS
        self.shown_findings: list[Finding] = []
        self.scanning = False
        self.changes = ""
        self._watch_timer: Timer | None = None
        self._digest: str | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Scanning…", id="summary")
        with TabbedContent(id="tabs"):
            with TabPane("Findings", id="findings-tab"), Horizontal():
                yield DataTable(id="checks", cursor_type="row", zebra_stripes=True)
                with Vertical(id="findings-pane"):
                    yield DataTable(
                        id="findings", cursor_type="row", zebra_stripes=True
                    )
                    yield Static("", id="detail")
            with TabPane("Onboarding", id="onboarding-tab"), VerticalScroll():
                yield Static("", id="onboarding", classes="page")
            with TabPane("Repairs", id="repairs-tab"), VerticalScroll():
                yield Static("", id="repairs", classes="page")
        yield Footer()

    def on_mount(self) -> None:
        self.sub_title = _plain(str(self.root))
        self.query_one("#checks", DataTable).add_columns("Status", "Check", "Count")
        self.query_one("#findings", DataTable).add_columns(
            "Severity", "Location", "Finding"
        )
        self.query_one("#checks", DataTable).focus()
        self.action_rescan()

    # Scanning

    def action_rescan(self) -> None:
        self.scanning = True
        self._render_summary()
        self._scan()

    @work(thread=True, exclusive=True, group="scan")
    def _scan(self) -> None:
        try:
            report = diagnose(self.root)
        except (OSError, RuntimeError) as error:
            if not get_current_worker().is_cancelled:
                self.call_from_thread(self._scan_failed, _plain(str(error)))
            return
        if not get_current_worker().is_cancelled:
            self.call_from_thread(self._show, report)

    def _scan_failed(self, message: str) -> None:
        self.scanning = False
        self.query_one("#summary", Static).update(
            Text(f"Scan failed: {message}", style="bold red")
        )

    def _show(self, report: Report) -> None:
        previous = self.report
        self.report = report
        self.scanning = False
        self.scanned_at = datetime.now().strftime("%H:%M:%S")
        if previous is None:
            self.changes = ""
        else:
            before = {finding_key(item) for item in previous.findings}
            after = {finding_key(item) for item in report.findings}
            self.changes = (
                f"{len(after - before)} new, {len(before - after)} resolved "
                "since the last scan"
            )
        self._render_summary()
        self._render_checks()
        self._render_findings()
        self.query_one("#onboarding", Static).update(onboarding_view(report))
        self.query_one("#repairs", Static).update(repairs_view(report))

    def _render_summary(self) -> None:
        summary = Text()
        if self.report is not None:
            projects = ", ".join(
                {"python": "Python", "node": "Node.js"}[kind]
                for kind in self.report.projects
            )
            errors = sum(item.severity == "error" for item in self.report.findings)
            warnings = len(self.report.findings) - errors
            summary.append(projects or "No project detected", style="bold")
            summary.append(" · ")
            summary.append(
                f"{errors} error{'' if errors == 1 else 's'}",
                style="bold red" if errors else "green",
            )
            summary.append(f", {warnings} warning{'' if warnings == 1 else 's'}")
            summary.append(f" · scanned {self.scanned_at}")
            if self.changes:
                summary.append(f" · {self.changes}")
        summary.append(" · watching files" if self._watch_timer else " · watch off")
        if self.scanning:
            summary.append(" · scanning…", style="italic")
        self.query_one("#summary", Static).update(summary)

    # Findings

    def _render_checks(self) -> None:
        assert self.report is not None
        table = self.query_one("#checks", DataTable)
        table.clear()
        table.add_row(
            Text("ALL", style="bold"),
            Text("All findings"),
            Text(str(len(self.report.findings))),
            key=ALL_FINDINGS,
        )
        for check in self.report.checks:
            label, style = _CHECK_STYLES[check.status]
            table.add_row(
                Text(label, style=style),
                Text(_plain(check.title)),
                Text(str(len(check.finding_indexes))),
                key=check.id,
            )
        keys = {ALL_FINDINGS, *(check.id for check in self.report.checks)}
        if self.selected_check not in keys:
            self.selected_check = ALL_FINDINGS
        table.move_cursor(row=table.get_row_index(self.selected_check))

    def _render_findings(self) -> None:
        assert self.report is not None
        if self.selected_check == ALL_FINDINGS:
            self.shown_findings = list(self.report.findings)
        else:
            check = next(
                item for item in self.report.checks if item.id == self.selected_check
            )
            self.shown_findings = [
                self.report.findings[index] for index in check.finding_indexes
            ]
        table = self.query_one("#findings", DataTable)
        table.clear()
        for finding in self.shown_findings:
            table.add_row(
                Text(
                    finding.severity.upper(), style=_SEVERITY_STYLES[finding.severity]
                ),
                Text(_location(finding)),
                Text(_plain(f"{finding.code}: {finding.message}")),
            )
        self._render_detail(0)

    def _render_detail(self, row: int) -> None:
        detail = self.query_one("#detail", Static)
        if not self.shown_findings:
            detail.update(Text("No findings for this check.", style="green"))
        elif 0 <= row < len(self.shown_findings):
            detail.update(finding_detail(self.shown_findings[row]))

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if self.report is None:
            return
        if event.data_table.id == "checks":
            key = event.row_key.value
            if key is not None and key != self.selected_check:
                self.selected_check = key
                self._render_findings()
        elif event.data_table.id == "findings":
            self._render_detail(event.cursor_row)

    def action_show_tab(self, tab: str) -> None:
        self.query_one("#tabs", TabbedContent).active = tab

    # Watching

    def action_toggle_watch(self) -> None:
        if self._watch_timer is not None:
            self._watch_timer.stop()
            self._watch_timer = None
        else:
            self._digest = None
            self._watch_timer = self.set_interval(self.watch_interval, self._poll)
            self._poll()
        self._render_summary()

    @work(thread=True, exclusive=True, group="poll")
    def _poll(self) -> None:
        digest = fingerprint(self.root).digest
        if not get_current_worker().is_cancelled:
            self.call_from_thread(self._compare, digest)

    def _compare(self, digest: str) -> None:
        if self._watch_timer is None:
            return
        if self._digest is not None and digest != self._digest:
            self.action_rescan()
        self._digest = digest
