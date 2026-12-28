"""Compare a scan with a saved base report for pull request review.

The base report is the JSON that ``repodoctor scan --json`` writes, usually
from the base branch in the same CI job. Comparing saved reports avoids
running Git in the scanned repository. The base file is untrusted input: it
is read with a size limit and validated field by field, and every value that
reaches Markdown is escaped.
"""

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

from .health import CHECK_TITLES
from .models import CheckStatus, Finding, Report, Severity, finding_key

MAX_REPORT_BYTES = 16 * 1024 * 1024
MAX_FINDINGS = 10_000
MAX_LISTED = 50
_CHECK_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}(?::[A-Za-z0-9][A-Za-z0-9_.-]{0,63})?")
_SEVERITIES: tuple[Severity, ...] = ("error", "warning")
_STATUSES: tuple[CheckStatus, ...] = ("passed", "warning", "failed")

Outcome = Literal["regressed", "changed", "improved", "unchanged"]


class BaseReportError(ValueError):
    """The base report is missing, too large, or not a RepoDoctor report."""


@dataclass(frozen=True)
class BaseReport:
    findings: tuple[Finding, ...]
    checks: dict[str, CheckStatus]


def _text(value: object, field: str, limit: int = 4096) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise BaseReportError(
            f"Each finding needs a {field} of up to {limit} characters."
        )
    return value


def _finding(value: object) -> Finding:
    if not isinstance(value, dict):
        raise BaseReportError("Each finding must be a JSON object.")
    severity = value.get("severity")
    if severity not in _SEVERITIES:
        raise BaseReportError("Each finding needs an error or warning severity.")
    line = value.get("line")
    if line is not None and (
        not isinstance(line, int) or isinstance(line, bool) or line < 1
    ):
        raise BaseReportError("Finding lines must be positive integers.")
    return Finding(
        severity,
        _text(value.get("code"), "code", 200),
        _text(value.get("message"), "message"),
        _text(value.get("path"), "path"),
        line,
        _text(value.get("recommendation", ""), "recommendation"),
    )


def parse_base(data: bytes | str) -> BaseReport:
    """Validate the parts of a scan report that a comparison uses."""
    try:
        parsed = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise BaseReportError("The base report is not valid JSON.") from None
    if not isinstance(parsed, dict) or not isinstance(parsed.get("findings"), list):
        raise BaseReportError(
            "The base report must be the output of repodoctor scan --json."
        )
    raw_findings = parsed["findings"]
    if len(raw_findings) > MAX_FINDINGS:
        raise BaseReportError(f"The base report has more than {MAX_FINDINGS} findings.")
    raw_checks = parsed.get("checks", [])
    if not isinstance(raw_checks, list) or len(raw_checks) > 1000:
        raise BaseReportError("The base report checks must be a list.")
    checks: dict[str, CheckStatus] = {}
    for check in raw_checks:
        if not (
            isinstance(check, dict)
            and isinstance(check.get("id"), str)
            and _CHECK_ID.fullmatch(check["id"])
            and check.get("status") in _STATUSES
        ):
            raise BaseReportError("Each base report check needs an id and a status.")
        checks[check["id"]] = check["status"]
    return BaseReport(tuple(_finding(item) for item in raw_findings), checks)


def read_base(path: Path) -> BaseReport:
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_REPORT_BYTES + 1)
    except OSError:
        raise BaseReportError("The base report could not be read.") from None
    if len(data) > MAX_REPORT_BYTES:
        raise BaseReportError("The base report is larger than 16 MiB.")
    return parse_base(data)


@dataclass(frozen=True)
class CheckChange:
    id: str
    title: str
    base: CheckStatus | None
    current: CheckStatus | None


@dataclass(frozen=True)
class Comparison:
    introduced: tuple[Finding, ...]
    resolved: tuple[Finding, ...]
    unchanged: int
    base_errors: int
    base_warnings: int
    errors: int
    warnings: int
    checks: tuple[CheckChange, ...]

    @property
    def outcome(self) -> Outcome:
        if any(finding.severity == "error" for finding in self.introduced):
            return "regressed"
        if self.introduced:
            return "changed"
        if self.resolved:
            return "improved"
        return "unchanged"

    def fails(self, threshold: Literal["error", "warning", "never"]) -> bool:
        if threshold == "never":
            return False
        if threshold == "warning":
            return bool(self.introduced)
        return self.outcome == "regressed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "outcome": self.outcome,
            "base": {"errors": self.base_errors, "warnings": self.base_warnings},
            "current": {"errors": self.errors, "warnings": self.warnings},
            "introduced": [asdict(finding) for finding in self.introduced],
            "resolved": [asdict(finding) for finding in self.resolved],
            "unchanged": self.unchanged,
            "checks": [asdict(change) for change in self.checks],
        }


def _counts(findings: tuple[Finding, ...]) -> tuple[int, int]:
    errors = sum(finding.severity == "error" for finding in findings)
    return errors, len(findings) - errors


def _title(check_id: str) -> str:
    if check_id.startswith("plugin:"):
        return f"Plugin {check_id.removeprefix('plugin:')}"
    return CHECK_TITLES.get(check_id, check_id)


def compare_reports(base: BaseReport, report: Report) -> Comparison:
    before = {finding_key(finding): finding for finding in base.findings}
    after = {finding_key(finding): finding for finding in report.findings}
    current_checks = {check.id: check.status for check in report.checks}
    ids = [*base.checks, *(key for key in current_checks if key not in base.checks)]
    changes = tuple(
        CheckChange(key, _title(key), base.checks.get(key), current_checks.get(key))
        for key in ids
        if base.checks.get(key) != current_checks.get(key)
    )
    return Comparison(
        tuple(finding for key, finding in after.items() if key not in before),
        tuple(finding for key, finding in before.items() if key not in after),
        sum(key in before for key in after),
        *_counts(base.findings),
        *_counts(report.findings),
        changes,
    )


_ESCAPES = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "|": "&#124;",
    "@": "&#64;",
    "\\": "\\\\",
    "`": "\\`",
    "*": "\\*",
    "_": "\\_",
    "[": "\\[",
    "]": "\\]",
    "~": "\\~",
    "#": "\\#",
    "!": "\\!",
}


def escape_markdown(text: str, limit: int = 300) -> str:
    """Render untrusted text as inert Markdown on one line."""
    flat = " ".join(text.split())
    if len(flat) > limit:
        flat = flat[: limit - 1] + "…"
    return "".join(
        _ESCAPES.get(char, char if char.isprintable() else "?") for char in flat
    )


_HEADINGS: dict[Outcome, str] = {
    "regressed": "Regression",
    "changed": "New warnings",
    "improved": "Improved",
    "unchanged": "No setup changes",
}
_STATUS_LABELS: dict[CheckStatus, str] = {
    "passed": "Passed",
    "warning": "Warning",
    "failed": "Failed",
}


def _finding_rows(findings: tuple[Finding, ...]) -> list[str]:
    rows = ["| Severity | Finding | Location |", "| --- | --- | --- |"]
    for finding in findings[:MAX_LISTED]:
        location = finding.path + (f":{finding.line}" if finding.line else "")
        rows.append(
            f"| {finding.severity.capitalize()} "
            f"| {escape_markdown(finding.code, 80)}: {escape_markdown(finding.message)} "
            f"| {escape_markdown(location, 200)} |"
        )
    if len(findings) > MAX_LISTED:
        rows.append(f"| | And {len(findings) - MAX_LISTED} more | |")
    return rows


def to_markdown(comparison: Comparison) -> str:
    """Render a pull request comment."""
    lines = [
        f"### RepoDoctor setup check: {_HEADINGS[comparison.outcome]}",
        "",
        (
            f"Errors: {comparison.base_errors} → {comparison.errors} · "
            f"Warnings: {comparison.base_warnings} → {comparison.warnings} · "
            f"{len(comparison.introduced)} introduced, "
            f"{len(comparison.resolved)} resolved, {comparison.unchanged} unchanged"
        ),
    ]
    for title, findings in (
        ("Introduced", comparison.introduced),
        ("Resolved", comparison.resolved),
    ):
        if findings:
            lines += [
                "",
                f"#### {title} ({len(findings)})",
                "",
                *_finding_rows(findings),
            ]
    if comparison.checks:
        lines += [
            "",
            "#### Check status changes",
            "",
            "| Check | Base | This branch |",
            "| --- | --- | --- |",
        ]
        for change in comparison.checks:
            base = _STATUS_LABELS[change.base] if change.base else "Not run"
            current = _STATUS_LABELS[change.current] if change.current else "Not run"
            lines.append(
                f"| {escape_markdown(change.title, 100)} | {base} | {current} |"
            )
    lines += [
        "",
        (
            "<sub>Compared with a saved base report by RepoDoctor. Results reflect "
            "the machine that ran both scans.</sub>"
        ),
    ]
    return "\n".join(lines) + "\n"
