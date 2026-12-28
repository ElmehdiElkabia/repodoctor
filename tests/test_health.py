import json
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

import httpx
import pytest
from typer.testing import CliRunner

from repodoctor.api import create_app
from repodoctor.cli import app
from repodoctor.diagnostics import diagnose
from repodoctor.health import badge_svg, build_card, card_markdown, card_svg
from repodoctor.models import CheckResult, Finding, Report

DEMO = Path(__file__).resolve().parents[1] / "examples" / "python-onboarding"
DAY = date(2026, 12, 28)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def outputs(report: Report, scanned_on: date | None = DAY) -> list[str]:
    card = build_card(report, scanned_on)
    return [
        json.dumps(card.to_dict()),
        card_svg(card),
        badge_svg(card),
        card_markdown(card),
    ]


def report_with(
    checks: list[CheckResult], findings: list[Finding] | None = None
) -> Report:
    return Report(
        Path("/private/acme-secret"), 0, tuple(findings or ()), (), tuple(checks)
    )


def test_demo_card_has_aggregates_but_no_project_details() -> None:
    report = diagnose(DEMO)
    card = build_card(report, DAY)
    assert card.to_dict() | {"version": ""} == {
        "status": "failing",
        "summary": "3 errors",
        "errors": 3,
        "warnings": 0,
        "checks_passed": 3,
        "checks_total": 6,
        "checks": [
            {"title": "Project metadata", "status": "passed"},
            {"title": "Python runtime", "status": "failed"},
            {"title": "Python dependencies", "status": "failed"},
            {"title": "Environment variables", "status": "failed"},
            {"title": "Python source", "status": "passed"},
            {"title": "Security", "status": "passed"},
        ],
        "projects": ["Python"],
        "scanned_on": "2026-12-28",
        "version": "",
    }
    private = [str(DEMO), DEMO.name, "flask", "REPODOCTOR_DEMO_DATABASE_URL"]
    private += [finding.message for finding in report.findings]
    for rendered in outputs(report):
        for value in private:
            assert value not in rendered


@pytest.mark.parametrize(
    "statuses,findings,expected",
    [
        (["passed", "passed"], [], ("healthy", "passing", "#1a7f37")),
        (
            ["passed", "warning"],
            [Finding("warning", "x", "y", ".")],
            ("warnings", "1 warning", "#9a6700"),
        ),
        (
            ["failed", "warning"],
            [Finding("error", "x", "y", "."), Finding("error", "x", "y", ".")],
            ("failing", "2 errors", "#cf222e"),
        ),
    ],
)
def test_status_summary_and_colors(
    statuses: list[str], findings: list[Finding], expected: tuple[str, str, str]
) -> None:
    checks = [
        CheckResult(check_id, "Title", status, ())  # type: ignore[arg-type]
        for check_id, status in zip(["metadata", "security"], statuses, strict=True)
    ]
    card = build_card(report_with(checks, findings))
    assert (card.status, card.summary) == expected[:2]
    assert f'fill="{expected[2]}"' in badge_svg(card)


def test_plugin_and_unknown_checks_use_fixed_labels() -> None:
    checks = [
        CheckResult("plugin:acme", "Acme internal secret policy", "passed", ()),
        CheckResult("plugin:other", "Other <script>", "warning", ()),
        CheckResult("future-check", "Future private title", "failed", ()),
    ]
    card = build_card(report_with(checks))
    assert [(check.title, check.status) for check in card.checks] == [
        ("Plugin checks", "warning"),
        ("Other checks", "failed"),
    ]
    for rendered in outputs(report_with(checks)):
        assert "acme" not in rendered.lower() and "script" not in rendered


def test_svgs_are_well_formed_escaped_and_stable_without_a_date() -> None:
    report = diagnose(DEMO)
    card = build_card(report)
    for svg in (card_svg(card), badge_svg(card, "a\"<b>&'")):
        root = ElementTree.fromstring(svg)
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert root.get("role") == "img"
        assert root.get("aria-label")
    assert ElementTree.fromstring(badge_svg(card, 'a"<b>')).get("aria-label") == (
        'a"<b>: 3 errors'
    )
    assert "Scanned" not in card_svg(card)
    assert outputs(report, None) == outputs(diagnose(DEMO), None)
    assert "Scanned 2026-12-28" in card_svg(build_card(report, DAY))


def test_cli_prints_each_format() -> None:
    runner = CliRunner()
    card = runner.invoke(app, ["card", str(DEMO), "--no-date"])
    assert card.exit_code == 0
    assert card.output == card_svg(build_card(diagnose(DEMO)))

    badge = runner.invoke(
        app, ["card", str(DEMO), "--format", "badge", "--label", "dev"]
    )
    assert badge.exit_code == 0
    assert 'aria-label="dev: 3 errors"' in badge.output

    markdown = runner.invoke(app, ["card", str(DEMO), "--format", "markdown"])
    assert markdown.output.startswith("### RepoDoctor setup health: Failing\n")
    assert "scanned " in markdown.output

    data = runner.invoke(app, ["card", str(DEMO), "--format", "json", "--no-date"])
    assert json.loads(data.output)["scanned_on"] is None

    assert runner.invoke(app, ["card", str(DEMO), "--label", ""]).exit_code == 2
    assert runner.invoke(app, ["card", str(DEMO), "--label", "x" * 25]).exit_code == 2


@pytest.mark.anyio
async def test_api_returns_a_card_for_local_requests_only() -> None:
    transport = httpx.ASGITransport(app=create_app(DEMO))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost"
    ) as client:
        rejected = await client.post(
            "/api/health-card", headers={"Origin": "http://untrusted.example"}
        )
        assert rejected.status_code == 403
        assert (await client.post("/api/health-card", json={})).status_code == 400
        response = await client.post("/api/health-card")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert set(body) == {"card", "svg", "badge", "markdown"}
    assert body["card"]["summary"] == "3 errors"
    assert str(DEMO) not in json.dumps(body)
