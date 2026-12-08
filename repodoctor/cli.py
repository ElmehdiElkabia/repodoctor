"""Command-line interface for RepoDoctor."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from .diagnostics import diagnose


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="repodoctor", description="Check a Python repository for common problems."
    )
    parser.add_argument(
        "path", nargs="?", default=".", type=Path, help="repository directory"
    )
    parser.add_argument("--json", action="store_true", help="output a JSON report")
    args = parser.parse_args(argv)

    try:
        report = diagnose(args.path)
    except (OSError, RuntimeError) as error:
        if args.json:
            print(json.dumps({"error": str(error)}), file=sys.stderr)
        else:
            print(f"repodoctor: {error}", file=sys.stderr)
        return 2

    if args.json:
        print(
            json.dumps(
                {
                    "root": str(report.root),
                    "files_checked": report.files_checked,
                    "findings": [asdict(finding) for finding in report.findings],
                },
                indent=2,
            )
        )
    else:
        for finding in report.findings:
            location = finding.path
            if finding.line is not None:
                location = f"{location}:{finding.line}"
            print(f"{location}: {finding.severity} [{finding.code}] {finding.message}")
        errors = sum(finding.severity == "error" for finding in report.findings)
        warnings = len(report.findings) - errors
        print(
            f"Checked {report.files_checked} Python file(s), {errors} error(s), {warnings} warning(s)."
        )

    return int(report.has_errors)
