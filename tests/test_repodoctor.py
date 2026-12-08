import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from rich.text import Text

from repodoctor import diagnose


class RepoDoctorTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "pyproject.toml").write_text('[project]\nname = "example"\n')

    def test_clean_project_is_checked_without_execution(self) -> None:
        (self.root / "main.py").write_text('raise RuntimeError("do not execute")\n')
        report = diagnose(self.root)
        self.assertEqual(report.files_checked, 1)
        self.assertEqual(report.findings, ())
        self.assertFalse(report.has_errors)

    def test_reports_metadata_and_syntax_errors(self) -> None:
        (self.root / "pyproject.toml").write_text("project = false\n")
        (self.root / "broken.py").write_text("\nreturn 42\n")
        (self.root / "encoded.py").write_bytes(b"# coding: latin-1\nname = 'caf\xe9'\n")

        report = diagnose(self.root)

        self.assertEqual(report.files_checked, 2)
        self.assertTrue(report.has_errors)
        self.assertEqual(
            [(finding.code, finding.path, finding.line) for finding in report.findings],
            [
                ("invalid-pyproject", "pyproject.toml", None),
                ("python-syntax", "broken.py", 2),
            ],
        )

    def test_malformed_metadata_is_reported(self) -> None:
        (self.root / "pyproject.toml").write_text("[project\n")
        self.assertEqual(diagnose(self.root).findings[0].code, "invalid-pyproject")

    def test_warnings_and_excluded_paths(self) -> None:
        (self.root / "pyproject.toml").unlink()
        for name in (".venv", "build", "venv"):
            directory = self.root / name
            directory.mkdir()
            (directory / "broken.py").write_text("def\n")
        (self.root / "linked.py").symlink_to(self.root / "venv" / "broken.py")

        report = diagnose(self.root)

        self.assertEqual(report.files_checked, 0)
        self.assertFalse(report.has_errors)
        self.assertEqual(
            [finding.code for finding in report.findings],
            ["missing-metadata", "no-python-files"],
        )
        (self.root / "setup.cfg").touch()
        self.assertEqual(
            [finding.code for finding in diagnose(self.root).findings],
            ["no-python-files"],
        )

    def test_cli_text_success(self) -> None:
        (self.root / "main.py").write_text("answer = 42\n")
        result = self.run_cli(str(self.root))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            "Checked 1 Python file(s), 0 error(s)", Text.from_ansi(result.stdout).plain
        )

    def test_cli_json_diagnostics(self) -> None:
        (self.root / "broken.py").write_text("def\n")
        result = self.run_cli("scan", str(self.root), "--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["root"], str(self.root.resolve()))
        self.assertEqual(report["files_checked"], 1)
        self.assertEqual(report["findings"][0]["code"], "python-syntax")

    def test_cli_invalid_target(self) -> None:
        result = self.run_cli("--json", str(self.root / "missing"))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("missing", json.loads(result.stderr)["error"])

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "repodoctor", *args],
            capture_output=True,
            text=True,
            check=False,
        )
