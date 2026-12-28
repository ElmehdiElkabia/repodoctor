"""The public demo's sample data stays real, current, and machine-neutral."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from dataclasses import fields
from pathlib import Path
from types import ModuleType
from typing import Any

from repodoctor.diagnostics import diagnose
from repodoctor.pull_request import parse_base
from repodoctor.snapshot_diff import ComparisonRow

REPOSITORY = Path(__file__).resolve().parents[1]
SCRIPT = REPOSITORY / "apps" / "dashboard" / "scripts" / "generate_demo_data.py"
SAMPLES = REPOSITORY / "apps" / "dashboard" / "demo" / "samples.json"


def _generator() -> ModuleType:
    spec = importlib.util.spec_from_file_location("generate_demo_data", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _committed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SAMPLES.read_text(encoding="utf-8"))
    return data


def _shape(data: dict[str, Any]) -> list[Any]:
    """Everything that should not depend on the machine that ran the script."""
    return [
        sorted(data),
        data["schema_version"],
        [
            (
                sample["id"],
                sorted(sample),
                sorted(sample["report"]),
                [check["id"] for check in sample["report"]["checks"]],
                sorted(
                    node["id"] for node in sample["report"]["dependency_map"]["nodes"]
                ),
                sorted(sample["repairs"]),
                sorted(sample["health"]),
                sorted(sample["health"]["card"]),
            )
            for sample in data["samples"]
        ],
        sorted(data["comparison"]),
        [sorted(row) for row in data["comparison"]["rows"]],
    ]


def test_committed_samples_cover_every_example_report() -> None:
    data = _committed()
    generator = _generator()
    assert [sample["id"] for sample in data["samples"]] == [
        name for name, _title, _description in generator.SAMPLES
    ]
    for sample in data["samples"]:
        assert sample["report"]["root"] == f"examples/{sample['id']}"
        parse_base(json.dumps(sample["report"]))
        fresh = diagnose(REPOSITORY / "examples" / sample["id"]).to_dict()
        assert sorted(sample["report"]) == sorted(fresh), (
            "The report shape changed: run "
            "python apps/dashboard/scripts/generate_demo_data.py"
        )
        assert [check["id"] for check in sample["report"]["checks"]] == [
            check["id"] for check in fresh["checks"]
        ]
        assert len(sample["report"]["root_causes"]["hypotheses"]) > 0
    expected = {field.name for field in fields(ComparisonRow)}
    assert all(set(row) == expected for row in data["comparison"]["rows"])
    assert any(row["relevance"] == "impact" for row in data["comparison"]["rows"])


def test_committed_samples_contain_no_machine_paths() -> None:
    text = SAMPLES.read_text(encoding="utf-8")
    for marker in (
        str(REPOSITORY),
        "/home/",
        "/Users/",
        "\\\\Users\\\\",
        "/tmp/",
        "/root/",
    ):
        assert marker not in text


def test_relative_rewrites_nested_values() -> None:
    relative = _generator()._relative
    value = {"a": ["/x/root/file", {"b": "/x/root"}], "n": 1, "t": None}
    assert relative(value, "/x/root", "examples/demo") == {
        "a": ["examples/demo/file", {"b": "examples/demo"}],
        "n": 1,
        "t": None,
    }


def test_generator_ignores_the_callers_environment(tmp_path: Path) -> None:
    output = tmp_path / "samples.json"
    environment = dict(os.environ)
    # A variable the python-onboarding example requires; it must not leak in.
    environment["REPODOCTOR_DEMO_DATABASE_URL"] = "from-the-caller"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(output)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    generated: dict[str, Any] = json.loads(output.read_text(encoding="utf-8"))
    assert _shape(generated) == _shape(_committed()), (
        "Demo samples are stale: run python apps/dashboard/scripts/generate_demo_data.py"
    )
    onboarding = next(s for s in generated["samples"] if s["id"] == "python-onboarding")
    assert "missing-env" in {
        finding["code"] for finding in onboarding["report"]["findings"]
    }
    text = output.read_text(encoding="utf-8")
    assert "from-the-caller" not in text
    assert str(REPOSITORY) not in text
