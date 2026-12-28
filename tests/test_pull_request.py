import json
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor.cli import app
from repodoctor.diagnostics import diagnose
from repodoctor.models import CheckResult, Finding, Report
from repodoctor.pull_request import (
    MAX_LISTED,
    BaseReport,
    BaseReportError,
    compare_reports,
    escape_markdown,
    parse_base,
    read_base,
    to_markdown,
)


def project(tmp_path: Path, name: str) -> Path:
    root = tmp_path / name
    root.mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname = "sample"\nversion = "1.0"\nrequires-python = ">=3.8"\n'
    )
    (root / "app.py").write_text("print('ok')\n")
    return root


def save(tmp_path: Path, root: Path) -> Path:
    path = tmp_path / "base.json"
    path.write_text(json.dumps(diagnose(root).to_dict()))
    return path


def finding(code: str, severity: str = "error", line: int | None = 1) -> Finding:
    return Finding(severity, code, f"{code} message", "app.py", line)  # type: ignore[arg-type]


def test_compares_findings_counts_and_check_statuses(tmp_path: Path) -> None:
    base = BaseReport(
        (finding("fixed"), finding("kept", "warning", 3)),
        {"metadata": "failed", "docker": "passed", "plugin:team": "warning"},
    )
    report = Report(
        tmp_path,
        0,
        (finding("kept", "warning", 9), finding("new")),
        checks=(
            CheckResult("metadata", "Metadata", "passed", ()),
            CheckResult("docker", "Docker", "passed", ()),
            CheckResult("security", "Security", "failed", (1,)),
        ),
    )

    comparison = compare_reports(base, report)

    assert [item.code for item in comparison.introduced] == ["new"]
    assert [item.code for item in comparison.resolved] == ["fixed"]
    assert comparison.unchanged == 1
    assert comparison.outcome == "regressed"
    assert [
        (change.title, change.base, change.current) for change in comparison.checks
    ] == [
        ("Project metadata", "failed", "passed"),
        ("Plugin team", "warning", None),
        ("Security", None, "failed"),
    ]
    data = comparison.to_dict()
    assert data["base"] == {"errors": 1, "warnings": 1}
    assert data["current"] == {"errors": 1, "warnings": 1}


@pytest.mark.parametrize(
    "base,current,outcome,fails",
    [
        ((), (finding("new"),), "regressed", {"error", "warning"}),
        ((), (finding("new", "warning"),), "changed", {"warning"}),
        ((finding("old"),), (), "improved", set()),
        ((finding("same"),), (finding("same", line=5),), "unchanged", set()),
    ],
)
def test_outcomes_and_failure_thresholds(
    tmp_path: Path,
    base: tuple[Finding, ...],
    current: tuple[Finding, ...],
    outcome: str,
    fails: set[str],
) -> None:
    comparison = compare_reports(BaseReport(base, {}), Report(tmp_path, 0, current))
    assert comparison.outcome == outcome
    assert {
        threshold
        for threshold in ("error", "warning", "never")
        if comparison.fails(threshold)
    } == fails


def test_markdown_escapes_untrusted_text_and_limits_rows(tmp_path: Path) -> None:
    hostile = Finding(
        "error",
        "python-syntax",
        "Bad `code` | [link](https://example.invalid) @org/team\n# heading",
        "<img src=x onerror=alert(1)>.py",
    )
    many = tuple(finding(f"code-{index}") for index in range(MAX_LISTED + 5))
    report = Report(tmp_path, 0, (hostile, *many))

    markdown = to_markdown(compare_reports(BaseReport((), {}), report))

    assert markdown.startswith("### RepoDoctor setup check: Regression\n")
    assert "<img" not in markdown and "@org" not in markdown
    assert "[link](" not in markdown and "\n# heading" not in markdown
    assert "&lt;img src=x onerror=alert(1)&gt;.py" in markdown
    assert "\\`code\\` &#124; \\[link\\](https://example.invalid) &#64;org/team" in (
        markdown
    )
    assert "| | And 6 more | |" in markdown
    assert escape_markdown("x" * 400).endswith("…")
    assert escape_markdown("a\x1bb") == "a?b"


def test_unchanged_markdown_has_no_tables(tmp_path: Path) -> None:
    markdown = to_markdown(compare_reports(BaseReport((), {}), Report(tmp_path, 0, ())))
    assert "No setup changes" in markdown and "|" not in markdown


def test_parses_real_scan_reports(tmp_path: Path) -> None:
    root = project(tmp_path, "base")
    (root / ".env.example").write_text("RD_PR_UNSET_NAME=\n")
    report = diagnose(root)
    saved = parse_base(json.dumps(report.to_dict()))
    assert saved.findings == report.findings
    assert saved.checks == {check.id: check.status for check in report.checks}


@pytest.mark.parametrize(
    "data",
    [
        b"not json",
        b"[]",
        b'{"findings": {}}',
        b'{"findings": [1]}',
        b'{"findings": [{"severity": "info", "code": "x", "message": "", "path": ""}]}',
        b'{"findings": [{"severity": "error", "code": 1, "message": "", "path": ""}]}',
        (
            b'{"findings": [{"severity": "error", "code": "x", "message": "", "path": "",'
            b' "line": true}]}'
        ),
        b'{"findings": [], "checks": [{"id": "Bad Id", "status": "passed"}]}',
        b'{"findings": [], "checks": [{"id": "metadata", "status": "ok"}]}',
        b"[" * 100_000,
    ],
)
def test_rejects_invalid_base_reports(data: bytes) -> None:
    with pytest.raises(BaseReportError):
        parse_base(data)


def test_read_base_is_bounded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from repodoctor import pull_request

    path = tmp_path / "base.json"
    path.write_text('{"findings": []}')
    monkeypatch.setattr(pull_request, "MAX_REPORT_BYTES", 4)
    with pytest.raises(BaseReportError, match="larger"):
        read_base(path)
    with pytest.raises(BaseReportError, match="could not be read"):
        read_base(tmp_path / "absent.json")


def test_cli_compares_a_branch_with_a_saved_base(tmp_path: Path) -> None:
    base = save(tmp_path, project(tmp_path, "base"))
    head = project(tmp_path, "head")
    (head / "broken.py").write_text("return 1\n")
    runner = CliRunner()

    text = runner.invoke(app, ["pr", str(head), "--base", str(base)])
    assert text.exit_code == 1
    assert "Setup check: REGRESSED" in text.output
    assert "+ ERROR python-syntax" in text.output
    assert "Python source: passed -> failed" in text.output

    markdown = runner.invoke(
        app, ["pr", str(head), "--base", str(base), "--markdown", "--fail-on", "never"]
    )
    assert markdown.exit_code == 0
    assert "#### Introduced (1)" in markdown.output
    assert str(tmp_path) not in markdown.output

    data = runner.invoke(app, ["pr", str(head), "--base", str(base), "--json"])
    assert json.loads(data.output)["outcome"] == "regressed"

    (head / "broken.py").unlink()
    same = runner.invoke(app, ["pr", str(head), "--base", str(base)])
    assert same.exit_code == 0 and "UNCHANGED" in same.output


def test_cli_rejects_bad_input(tmp_path: Path) -> None:
    root = project(tmp_path, "head")
    runner = CliRunner()
    bad = tmp_path / "bad.json"
    bad.write_text('{"findings": 1}')
    for arguments in (
        ["--base", str(bad)],
        ["--base", str(tmp_path / "absent.json")],
        ["--base", str(save(tmp_path, root)), "--json", "--markdown"],
    ):
        result = runner.invoke(app, ["pr", str(root), *arguments])
        assert result.exit_code == 2


def test_fixed_finding_copies_are_not_duplicated(tmp_path: Path) -> None:
    item = finding("same")
    comparison = compare_reports(
        BaseReport((item, replace(item, line=2)), {}),
        Report(tmp_path, 0, (item,)),
    )
    assert (comparison.introduced, comparison.resolved, comparison.unchanged) == (
        (),
        (),
        1,
    )
