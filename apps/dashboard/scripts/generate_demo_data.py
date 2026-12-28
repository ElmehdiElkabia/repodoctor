"""Generate the public demo's sample data from RepoDoctor's own engine.

Run from the repository root after changing a report shape or an example:

    python apps/dashboard/scripts/generate_demo_data.py

The demo at /demo/ renders this file without a server. Every value comes
from the same functions the local API calls, run against the projects in
examples/. The script restarts itself with a minimal environment so the
caller's variables and repair history cannot reach the samples, then
replaces each absolute project path with its path inside the repository.
Machine observations (installed runtimes, Docker, ports) are those of the
machine that runs it, and the file records its operating system.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parents[3]
OUTPUT = REPOSITORY / "apps" / "dashboard" / "demo" / "samples.json"
SCHEMA_VERSION = 1
CLEAN_MARKER = "REPODOCTOR_DEMO_CLEAN"
# (example directory, title, what the sample shows)
SAMPLES = (
    (
        "dependency-map",
        "Full-stack service",
        (
            "A Next.js frontend, a Flask API, PostgreSQL, and Redis described in "
            "Compose, with dependencies not yet installed."
        ),
    ),
    (
        "python-onboarding",
        "Python onboarding",
        (
            "A new contributor's first checkout: a Python version mismatch, "
            "missing packages, and an unset environment variable."
        ),
    ),
    (
        "node-onboarding",
        "Node.js onboarding",
        (
            "A Node.js project with an unsupported runtime, missing packages, and "
            "an unset environment variable."
        ),
    ),
)
COMPARISON_EXAMPLE = "python-onboarding"


def _clean_environment(state: str) -> dict[str, str]:
    keep = {"PATH", "LANG", "LC_ALL", "SYSTEMROOT", "TMPDIR", "TEMP", "TMP"}
    environment = {key: value for key, value in os.environ.items() if key in keep}
    environment.update(
        HOME=state,
        XDG_STATE_HOME=state,
        REPODOCTOR_NO_PLUGINS="1",
    )
    environment[CLEAN_MARKER] = "1"
    return environment


def _relative(value: Any, root: str, replacement: str) -> Any:
    """Replace the absolute project root anywhere in a JSON value."""
    if isinstance(value, str):
        return value.replace(root, replacement)
    if isinstance(value, list):
        return [_relative(item, root, replacement) for item in value]
    if isinstance(value, dict):
        return {key: _relative(item, root, replacement) for key, item in value.items()}
    return value


def build(captured: date) -> dict[str, Any]:
    from repodoctor._version import package_version
    from repodoctor.checks import environments
    from repodoctor.diagnostics import diagnose
    from repodoctor.health import badge_svg, build_card, card_markdown, card_svg
    from repodoctor.project import load_project
    from repodoctor.repairs import overview
    from repodoctor.snapshot_diff import compare
    from repodoctor.snapshots import capture

    samples = []
    for name, title, description in SAMPLES:
        root = (REPOSITORY / "examples" / name).resolve()
        report = diagnose(root)
        card = build_card(report, captured)
        sample = {
            "id": name,
            "title": title,
            "description": description,
            "report": report.to_dict(),
            "repairs": overview(root, report),
            "health": {
                "card": card.to_dict(),
                "svg": card_svg(card),
                "badge": badge_svg(card),
                "markdown": card_markdown(card),
            },
        }
        samples.append(_relative(sample, str(root), f"examples/{name}"))

    # Two real captures of one example: a machine with the required variable
    # names set, then the same machine without them. Values are never read.
    root = (REPOSITORY / "examples" / COMPARISON_EXAMPLE).resolve()
    required = environments.required_environment(load_project(root))
    for variable in required:
        os.environ[variable] = "demo"
    baseline = capture(root)
    for variable in required:
        del os.environ[variable]
    candidate = capture(root)
    rows = [asdict(row) for row in compare(baseline, candidate)]

    return {
        "schema_version": SCHEMA_VERSION,
        "repodoctor_version": package_version(),
        "captured_on": captured.isoformat(),
        "platform": {"os": platform.system(), "architecture": platform.machine()},
        "samples": samples,
        "comparison": {
            "example": f"examples/{COMPARISON_EXAMPLE}",
            "baseline": "Required environment variable names set",
            "candidate": "The same machine without them",
            "rows": rows,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the demo sample data.")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    output = parser.parse_args().output.resolve()
    if os.environ.get(CLEAN_MARKER) != "1":
        with tempfile.TemporaryDirectory(prefix="repodoctor-demo-") as state:
            command = [
                sys.executable,
                "-I",
                str(Path(__file__).resolve()),
                "--output",
                str(output),
            ]
            return subprocess.run(
                command, env=_clean_environment(state), cwd=state, check=False
            ).returncode
    sys.path.insert(0, str(REPOSITORY))
    data = build(datetime.now(UTC).date())
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote {len(data['samples'])} samples to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
