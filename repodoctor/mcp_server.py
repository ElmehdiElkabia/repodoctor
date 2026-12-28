"""Read-only MCP server bound to a repository selected by the operator at startup."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import environment_history
from ._version import package_version
from .diagnostics import diagnose
from .health import badge_svg, build_card, card_markdown, card_svg
from .models import Report
from .onboarding import to_markdown
from .project import validate_root
from .repairs import overview
from .snapshot_diff import compare
from .snapshot_models import MAX_SNAPSHOT_BYTES, SnapshotError, parse_snapshot

INSTRUCTIONS = """\
RepoDoctor diagnoses why a local Python or Node.js checkout does not run.
Every tool works on the one repository chosen when the server started and
none of them change files, install software, or run project code.

Start with scan_repository, or get_onboarding_guide for an ordered setup
checklist. Each finding has a stable code, a severity, a
location, and a recommended action; root_causes ranks the likely origins
and dependency_map shows affected components. plan_repairs previews fixes
for the operator to approve in the RepoDoctor CLI. Use the checkpoint and
snapshot tools to explain environment drift. Reports name environment
variables but never include their values.
"""

_READ_ONLY = ToolAnnotations(
    read_only_hint=True, idempotent_hint=True, open_world_hint=False
)
CheckpointId = Annotated[int, Field(ge=1, le=environment_history.MAX_ID)]
SnapshotText = Annotated[
    str,
    Field(
        max_length=MAX_SNAPSHOT_BYTES,
        description="The complete contents of a RepoDoctor snapshot JSON file",
    ),
]


def create_server(path: str | Path) -> MCPServer:
    root = validate_root(path)
    scan_lock = Lock()
    server = MCPServer(
        name="repodoctor",
        title="RepoDoctor",
        instructions=INSTRUCTIONS,
        version=package_version(),
        log_level="WARNING",
    )

    @contextmanager
    def local_scan() -> Iterator[None]:
        if not scan_lock.acquire(blocking=False):
            raise ToolError("A scan is already running. Try again when it finishes.")
        try:
            try:
                resolved = validate_root(root)
            except (OSError, RuntimeError):
                resolved = None
            if resolved != root:
                raise ToolError("The configured repository is unavailable.")
            yield
        finally:
            scan_lock.release()

    def scan() -> Report:
        try:
            return diagnose(root)
        except (OSError, RuntimeError) as error:
            raise ToolError("The configured repository is unavailable.") from error

    @server.tool(title="Scan repository", annotations=_READ_ONLY)
    def scan_repository() -> dict[str, Any]:
        """Diagnose the configured repository.

        Returns the same report as `repodoctor scan --json`: findings with
        recommended actions, per-check statuses, the dependency map, and
        ranked root-cause hypotheses that index into findings.
        """
        with local_scan():
            return scan().to_dict()

    @server.tool(title="Plan repairs", annotations=_READ_ONLY)
    def plan_repairs() -> dict[str, Any]:
        """Preview repairs for the current findings without applying them.

        Returns fresh findings, ordered actions with their risk, prerequisites,
        and either a line-level change preview or manual guidance, plus past
        repair runs. The operator applies changes with `repodoctor fix`.
        """
        with local_scan():
            report = scan()
            try:
                return overview(root, report)
            except (OSError, RuntimeError, ValueError, TypeError) as error:
                raise ToolError("Repair history is unavailable.") from error

    @server.tool(title="Get onboarding guide", annotations=_READ_ONLY)
    def get_onboarding_guide() -> dict[str, Any]:
        """Return an ordered setup checklist for a fresh clone.

        Steps cover runtimes, dependencies, configuration, services, and
        verification, with commands derived from the repository's files.
        Each status (done, action, or review) and finding reference describes
        this machine. `markdown` is a shareable checklist without local
        results, suitable for an onboarding document.
        """
        with local_scan():
            report = scan()
        data = report.to_dict()
        return {
            "findings": data["findings"],
            **data["onboarding"],
            "markdown": to_markdown(report.onboarding, root.name),
        }

    @server.tool(title="Get health card", annotations=_READ_ONLY)
    def get_health_card() -> dict[str, Any]:
        """Summarize the scan as a shareable health card.

        Returns aggregate results only (overall status, counts, and a status
        per check) plus Markdown, a card SVG, and a badge SVG. The card holds
        no paths, package or variable names, values, or finding messages.
        """
        with local_scan():
            report = scan()
        card = build_card(report, datetime.now(UTC).date())
        return {
            "card": card.to_dict(),
            "markdown": card_markdown(card),
            "svg": card_svg(card),
            "badge": badge_svg(card),
        }

    @server.tool(title="List environment checkpoints", annotations=_READ_ONLY)
    def list_checkpoints(before: CheckpointId | None = None) -> dict[str, Any]:
        """List recorded environment checkpoints, newest first.

        Each entry has its health, Git commit, drift from the previous
        checkpoint, and whether it is a regression. Pass `next_before` as
        `before` to read older entries.
        """
        try:
            result = environment_history.timeline(root, before=before)
        except (OSError, RuntimeError, SnapshotError, sqlite3.Error) as error:
            raise ToolError("Environment history is unavailable.") from error
        return asdict(result)

    @server.tool(title="Compare environment checkpoints", annotations=_READ_ONLY)
    def compare_checkpoints(
        baseline: CheckpointId | None = None, candidate: CheckpointId | None = None
    ) -> dict[str, Any]:
        """Compare two recorded checkpoints and explain relevant drift.

        Omit both IDs to compare the two most recent checkpoints. Use the
        working checkpoint as the baseline.
        """
        if (baseline is None) != (candidate is None):
            raise ToolError("Pass both checkpoint IDs, or neither.")
        ids = None if baseline is None or candidate is None else (baseline, candidate)
        try:
            return environment_history.compare_checkpoints(root, ids).to_dict()
        except environment_history.HistoryError as error:
            raise ToolError(str(error)) from error
        except (OSError, RuntimeError, SnapshotError, sqlite3.Error) as error:
            raise ToolError("Environment history is unavailable.") from error

    @server.tool(title="Compare snapshot files", annotations=_READ_ONLY)
    def compare_snapshots(
        baseline: SnapshotText, candidate: SnapshotText
    ) -> dict[str, Any]:
        """Compare two exported snapshots, such as from two machines.

        Pass file contents produced by `repodoctor snapshot --output`, using
        the working machine as the baseline. Rows flag potential blockers,
        version drift, and one-sided or uncertain observations.
        """
        snapshots = []
        for side, text in (("Baseline", baseline), ("Candidate", candidate)):
            try:
                snapshots.append(parse_snapshot(text))
            except SnapshotError as error:
                raise ToolError(f"{side} snapshot: {error}") from error
        return {"rows": [asdict(row) for row in compare(*snapshots)]}

    return server
