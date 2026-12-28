import asyncio
import json
import os
import shutil
import sys
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, TypeVar

import pytest

pytest.importorskip("mcp")

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.types import CallToolResult, TextContent

from repodoctor import environment_history as history
from repodoctor.cli import main
from repodoctor.diagnostics import diagnose
from repodoctor.mcp_server import create_server
from repodoctor.onboarding import to_markdown
from repodoctor.repairs import overview
from repodoctor.snapshot_models import Platform, Snapshot, VersionObservation
from repodoctor.snapshots import encode_snapshot

DEMO = Path(__file__).resolve().parents[1] / "examples" / "python-onboarding"
T = TypeVar("T")

GOOD = Snapshot(
    Platform("linux", "x86_64"),
    {"python": VersionObservation("available", "3.12")},
    {"python:app": VersionObservation("available", "1.0")},
    {"docker": "available"},
    {"8080": "free"},
    {"DATABASE_URL": "present"},
)
FAILED = replace(GOOD, environment={"DATABASE_URL": "missing"})


def session(root: Path, use: Callable[[Client], Awaitable[T]]) -> T:
    async def run() -> T:
        async with Client(create_server(root)) as client:
            return await use(client)

    return asyncio.run(run())


def call(root: Path, tool: str, arguments: dict[str, Any] | None = None) -> Any:
    return session(root, lambda client: client.call_tool(tool, arguments or {}))


def text(result: CallToolResult) -> str:
    return "".join(
        block.text for block in result.content if isinstance(block, TextContent)
    )


def payload(result: CallToolResult) -> dict[str, Any]:
    assert not result.is_error, text(result)
    content: dict[str, Any] | None = result.structured_content
    assert content is not None
    return content


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    root = tmp_path / "checkout"
    root.mkdir()
    return root.resolve()


def test_lists_only_read_only_tools_scoped_to_the_startup_repository() -> None:
    tools = session(DEMO, lambda client: client.list_tools()).tools
    assert {tool.name: sorted(tool.input_schema["properties"]) for tool in tools} == {
        "scan_repository": [],
        "plan_repairs": [],
        "get_onboarding_guide": [],
        "get_health_card": [],
        "list_checkpoints": ["before"],
        "compare_checkpoints": ["baseline", "candidate"],
        "compare_snapshots": ["baseline", "candidate"],
    }
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert "path" not in json.dumps(tool.input_schema).lower()


def test_scan_matches_the_cli_report_and_omits_environment_values(
    checkout: Path,
) -> None:
    (checkout / ".env.example").write_text("API_TOKEN=template-value\nMISSING=x\n")
    (checkout / ".env").write_text("API_TOKEN=dotenv-secret-value\n")
    (checkout / "pyproject.toml").write_text('[project]\nrequires-python = ">=3"\n')

    result = call(checkout, "scan_repository")

    report = payload(result)
    assert report == diagnose(checkout).to_dict()
    assert "missing-env" in {finding["code"] for finding in report["findings"]}
    serialized = text(result) + json.dumps(report)
    assert "MISSING" in serialized
    assert "dotenv-secret-value" not in serialized
    assert "template-value" not in serialized


def test_scan_reports_the_demo_root_causes() -> None:
    report = payload(call(DEMO, "scan_repository"))
    codes = {finding["code"] for finding in report["findings"]}
    assert {"python-version", "missing-python-dependency", "missing-env"} <= codes
    assert report["root_causes"]["hypotheses"]


def test_repair_plan_previews_without_changing_files(checkout: Path) -> None:
    config = checkout / "repodoctor.toml"
    config.write_text('ports = ["8000"]\n')

    plan = payload(call(checkout, "plan_repairs"))

    assert config.read_text() == 'ports = ["8000"]\n'
    assert plan == overview(checkout, diagnose(checkout))
    assert plan["history"] == []
    edit = next(action for action in plan["actions"] if action["changes"])
    assert edit["path"] == "repodoctor.toml"
    assert edit["changes"][0]["after"] == "ports = [8000]"


def test_checkpoint_tools_page_and_compare_recorded_history(checkout: Path) -> None:
    assert payload(call(checkout, "list_checkpoints"))["entries"] == []
    assert not (checkout.parent / "state").exists()
    first = history.save(checkout, GOOD, "a" * 40)
    second = history.save(checkout, FAILED, "b" * 40)

    async def use(client: Client) -> list[CallToolResult]:
        return [
            await client.call_tool("list_checkpoints", {}),
            await client.call_tool("compare_checkpoints", {}),
            await client.call_tool(
                "compare_checkpoints", {"baseline": first.id, "candidate": second.id}
            ),
            await client.call_tool("compare_checkpoints", {"baseline": first.id}),
            await client.call_tool(
                "compare_checkpoints", {"baseline": first.id, "candidate": first.id}
            ),
            await client.call_tool("list_checkpoints", {"before": 0}),
        ]

    timeline, latest, chosen, partial, same, invalid = session(checkout, use)

    entries = payload(timeline)["entries"]
    assert [entry["checkpoint"]["id"] for entry in entries] == [second.id, first.id]
    assert entries[0]["regression"] is True
    assert payload(latest) == payload(chosen)
    assert payload(chosen)["regression"] is True
    assert partial.is_error and "both checkpoint IDs" in text(partial)
    assert same.is_error and "two distinct checkpoint IDs" in text(same)
    assert invalid.is_error


def test_compare_snapshots_validates_both_files() -> None:
    async def use(client: Client) -> list[CallToolResult]:
        return [
            await client.call_tool(
                "compare_snapshots",
                {
                    "baseline": encode_snapshot(GOOD),
                    "candidate": encode_snapshot(FAILED),
                },
            ),
            await client.call_tool(
                "compare_snapshots",
                {"baseline": encode_snapshot(GOOD), "candidate": "{"},
            ),
        ]

    compared, malformed = session(DEMO, use)

    rows = payload(compared)["rows"]
    assert any(row["name"] == "DATABASE_URL" for row in rows)
    assert malformed.is_error and "Candidate snapshot:" in text(malformed)


def test_scan_rejects_a_repository_that_disappeared(tmp_path: Path) -> None:
    root = tmp_path / "gone"
    root.mkdir()
    server = create_server(root)
    shutil.rmtree(root)

    async def run() -> CallToolResult:
        async with Client(server) as client:
            return await client.call_tool("scan_repository", {})

    result = asyncio.run(run())
    assert result.is_error
    assert "configured repository is unavailable" in text(result)


def test_cli_rejects_an_inaccessible_directory(tmp_path: Path) -> None:
    assert main(["mcp", str(tmp_path / "missing")]) == 2


def test_stdio_transport_serves_scans_from_the_cli() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "repodoctor", "mcp", str(DEMO)],
        env={key: os.environ[key] for key in ("PATH", "HOME") if key in os.environ},
    )

    async def run() -> CallToolResult:
        async with Client(params) as client:
            return await client.call_tool("scan_repository", {})

    report = payload(asyncio.run(run()))
    assert report["root"] == str(DEMO)


def test_onboarding_guide_includes_findings_and_shareable_markdown() -> None:
    guide = payload(call(DEMO, "get_onboarding_guide"))
    report = diagnose(DEMO)
    assert guide["steps"] == report.to_dict()["onboarding"]["steps"]
    assert guide["findings"] == report.to_dict()["findings"]
    assert guide["markdown"] == to_markdown(report.onboarding, DEMO.name)


def test_health_card_holds_aggregates_without_paths() -> None:
    result = payload(call(DEMO, "get_health_card"))
    assert set(result) == {"card", "markdown", "svg", "badge"}
    assert result["card"]["status"] == "failing"
    assert str(DEMO) not in json.dumps(result)
