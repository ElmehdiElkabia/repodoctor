"""Summarize a scan as a shareable health card.

A card holds only aggregate results: the overall status, error and warning
counts, a status per check under RepoDoctor's own check titles, the detected
project kinds, an optional scan date, and the RepoDoctor version. It never
includes paths, package or variable names, values, finding messages, or text
supplied by plugins, so it is safe to publish in a README or pull request.
"""

from dataclasses import dataclass
from datetime import date
from typing import Any, Literal
from xml.sax.saxutils import escape as _escape

from ._version import package_version
from .models import CheckStatus, Report

HealthStatus = Literal["healthy", "warnings", "failing"]

# Fixed labels keep project- and plugin-supplied text out of the card.
CHECK_TITLES = {
    "metadata": "Project metadata",
    "python-runtime": "Python runtime",
    "python-dependencies": "Python dependencies",
    "node-runtime": "Node.js runtime",
    "node-dependencies": "Node.js dependencies",
    "environment": "Environment variables",
    "ports": "Local TCP ports",
    "docker": "Docker availability",
    "python-source": "Python source",
    "dependency-map": "Dependency map",
    "security": "Security",
    "plugins": "Plugins",
}
_PLUGIN_CHECKS = "Plugin checks"
_OTHER_CHECKS = "Other checks"
_PROJECTS = {"python": "Python", "node": "Node.js"}
_RANK: dict[CheckStatus, int] = {"passed": 0, "warning": 1, "failed": 2}
_COLORS = {"healthy": "#1a7f37", "warnings": "#9a6700", "failing": "#cf222e"}
_CHECK_COLORS: dict[CheckStatus, str] = {
    "passed": "#1a7f37",
    "warning": "#9a6700",
    "failed": "#cf222e",
}
_CHECK_LABELS: dict[CheckStatus, str] = {
    "passed": "Passed",
    "warning": "Warning",
    "failed": "Failed",
}
_FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


@dataclass(frozen=True)
class CardCheck:
    title: str
    status: CheckStatus


@dataclass(frozen=True)
class HealthCard:
    status: HealthStatus
    errors: int
    warnings: int
    checks: tuple[CardCheck, ...]
    projects: tuple[str, ...]
    scanned_on: str | None
    version: str

    @property
    def passed(self) -> int:
        return sum(check.status == "passed" for check in self.checks)

    @property
    def summary(self) -> str:
        if self.status == "failing":
            return _plural(self.errors, "error")
        if self.status == "warnings":
            return _plural(self.warnings, "warning")
        return "passing"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "summary": self.summary,
            "errors": self.errors,
            "warnings": self.warnings,
            "checks_passed": self.passed,
            "checks_total": len(self.checks),
            "checks": [
                {"title": check.title, "status": check.status} for check in self.checks
            ],
            "projects": list(self.projects),
            "scanned_on": self.scanned_on,
            "version": self.version,
        }


def escape(text: str) -> str:
    """Escape text for SVG element content and quoted attributes."""
    return _escape(text, {'"': "&quot;", "'": "&apos;"})


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def build_card(report: Report, scanned_on: date | None = None) -> HealthCard:
    """Reduce a report to shareable aggregate results."""
    statuses: dict[str, CheckStatus] = {}
    for check in report.checks:
        if check.id.startswith("plugin:"):
            title = _PLUGIN_CHECKS
        else:
            title = CHECK_TITLES.get(check.id, _OTHER_CHECKS)
        current = statuses.get(title)
        if current is None or _RANK[check.status] > _RANK[current]:
            statuses[title] = check.status
    errors = sum(finding.severity == "error" for finding in report.findings)
    warnings = len(report.findings) - errors
    status: HealthStatus = (
        "failing"
        if errors or "failed" in statuses.values()
        else "warnings"
        if warnings or "warning" in statuses.values()
        else "healthy"
    )
    return HealthCard(
        status,
        errors,
        warnings,
        tuple(CardCheck(title, value) for title, value in statuses.items()),
        tuple(_PROJECTS[kind] for kind in report.projects if kind in _PROJECTS),
        scanned_on.isoformat() if scanned_on else None,
        package_version(),
    )


def _text_width(text: str, size: float = 11) -> int:
    # An average glyph width keeps the layout dependency-free and stable.
    return round(len(text) * size * 0.6)


def badge_svg(card: HealthCard, label: str = "setup") -> str:
    """Render a compact README badge."""
    message = card.summary
    left = _text_width(label) + 12
    right = _text_width(message) + 12
    width = left + right
    title = escape(f"{label}: {message}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" '
        f'role="img" aria-label="{title}"><title>{title}</title>'
        f'<rect width="{left}" height="20" rx="3" fill="#555"/>'
        f'<rect x="{left}" width="{right}" height="20" rx="3" '
        f'fill="{_COLORS[card.status]}"/>'
        f'<rect x="{left}" width="4" height="20" fill="{_COLORS[card.status]}"/>'
        f'<g fill="#fff" font-family="{_FONT}" font-size="11">'
        f'<text x="{left / 2}" y="14" text-anchor="middle">{escape(label)}</text>'
        f'<text x="{left + right / 2}" y="14" text-anchor="middle">'
        f"{escape(message)}</text></g></svg>\n"
    )


def card_svg(card: HealthCard) -> str:
    """Render a summary card with one row per check."""
    width, row, top = 480, 24, 98
    height = top + row * max(len(card.checks) - 1, 0) + 48
    color = _COLORS[card.status]
    status = {"healthy": "Healthy", "warnings": "Warnings", "failing": "Failing"}[
        card.status
    ]
    headline = (
        f"{card.passed} of {len(card.checks)} checks passed · "
        f"{_plural(card.errors, 'error')} · {_plural(card.warnings, 'warning')}"
    )
    label = escape(f"RepoDoctor setup health: {status}. {headline}")
    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{label}">'
        ),
        f"<title>{label}</title>",
        (
            f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" '
            'fill="#ffffff" stroke="#d0d7de"/>'
        ),
        f'<g font-family="{_FONT}" fill="#1f2328">',
        (
            '<text x="20" y="32" font-size="15" font-weight="600">'
            "RepoDoctor setup health</text>"
        ),
        (
            f'<rect x="{width - 108}" y="16" width="88" height="24" rx="12" '
            f'fill="{color}"/>'
        ),
        (
            f'<text x="{width - 64}" y="32" font-size="12" font-weight="600" '
            f'fill="#ffffff" text-anchor="middle">{status}</text>'
        ),
        f'<text x="20" y="60" font-size="12" fill="#59636e">{escape(headline)}</text>',
        f'<line x1="20" y1="74" x2="{width - 20}" y2="74" stroke="#d0d7de"/>',
    ]
    for index, check in enumerate(card.checks):
        y = top + index * row
        check_color = _CHECK_COLORS[check.status]
        parts += [
            f'<circle cx="26" cy="{y - 4}" r="5" fill="{check_color}"/>',
            f'<text x="40" y="{y}" font-size="13">{escape(check.title)}</text>',
            (
                f'<text x="{width - 20}" y="{y}" font-size="12" fill="{check_color}" '
                f'text-anchor="end">{_CHECK_LABELS[check.status]}</text>'
            ),
        ]
    footer = " · ".join(
        item
        for item in (
            *card.projects,
            f"Scanned {card.scanned_on}" if card.scanned_on else "",
            f"RepoDoctor {card.version}" if card.version else "RepoDoctor",
        )
        if item
    )
    parts += [
        (
            f'<text x="20" y="{height - 16}" font-size="11" fill="#59636e">'
            f"{escape(footer)}</text>"
        ),
        "</g></svg>\n",
    ]
    return "".join(parts)


def card_markdown(card: HealthCard) -> str:
    """Render the card as Markdown for a README or pull request comment."""
    status = {"healthy": "Healthy", "warnings": "Warnings", "failing": "Failing"}[
        card.status
    ]
    lines = [
        f"### RepoDoctor setup health: {status}",
        "",
        (
            f"{card.passed} of {len(card.checks)} checks passed, "
            f"{_plural(card.errors, 'error')}, {_plural(card.warnings, 'warning')}."
        ),
        "",
        "| Check | Status |",
        "| --- | --- |",
        *(
            f"| {check.title} | {_CHECK_LABELS[check.status]} |"
            for check in card.checks
        ),
    ]
    details = [*card.projects]
    if card.scanned_on:
        details.append(f"scanned {card.scanned_on}")
    details.append(f"RepoDoctor {card.version}" if card.version else "RepoDoctor")
    lines += ["", f"<sub>{' · '.join(details)}</sub>"]
    return "\n".join(lines) + "\n"
