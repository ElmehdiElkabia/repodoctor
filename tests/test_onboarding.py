import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repodoctor.cli import app
from repodoctor.diagnostics import diagnose
from repodoctor.onboarding import to_markdown
from repodoctor.onboarding_models import Step

DEMO = Path(__file__).resolve().parents[1] / "examples" / "python-onboarding"


def steps(root: Path) -> dict[str, Step]:
    return {step.id: step for step in diagnose(root).onboarding.steps}


def test_demo_guide_orders_steps_and_links_local_blockers() -> None:
    report = diagnose(DEMO)
    guide = report.onboarding
    assert [step.id for step in guide.steps] == [
        "python-runtime",
        "python-dependencies",
        "environment",
        "verify",
    ]
    by_id = {step.id: step for step in guide.steps}
    assert by_id["python-runtime"].status == "action"
    assert by_id["python-runtime"].detail == "Install Python <3.11."
    assert by_id["environment"].commands == ("cp .env.example .env",)
    assert "REPODOCTOR_DEMO_DATABASE_URL" in by_id["environment"].detail
    assert by_id["verify"].status == "review"
    linked = sorted(i for step in guide.steps for i in step.finding_indexes)
    assert linked == list(range(len(report.findings)))
    assert report.to_dict()["onboarding"] == guide.to_dict()


@pytest.mark.parametrize(
    "files,command",
    [
        ({"uv.lock": ""}, ("uv sync",)),
        ({"poetry.lock": ""}, ("poetry install",)),
        ({"Pipfile": "", "Pipfile.lock": "{}"}, ("pipenv sync --dev",)),
        (
            {"requirements.txt": "flask\n", "requirements-dev.txt": "pytest\n"},
            (
                "python -m venv .venv",
                "source .venv/bin/activate",
                "python -m pip install -r requirements.txt",
                "python -m pip install -r requirements-dev.txt",
                "python -m pip install -e .",
            ),
        ),
    ],
)
def test_python_install_commands_follow_the_lockfile(
    tmp_path: Path, files: dict[str, str], command: tuple[str, ...]
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = []\n'
    )
    for name, content in files.items():
        (tmp_path / name).write_text(content)
    assert steps(tmp_path)["python-dependencies"].commands == command


@pytest.mark.parametrize(
    "files,manifest,command",
    [
        ({"package-lock.json": "{}"}, {}, ("npm ci",)),
        (
            {"pnpm-lock.yaml": ""},
            {"packageManager": "pnpm@9.0.0"},
            ("corepack enable", "pnpm install --frozen-lockfile"),
        ),
        ({"yarn.lock": ""}, {}, ("yarn install --frozen-lockfile",)),
        ({"yarn.lock": "", ".yarnrc.yml": ""}, {}, ("yarn install --immutable",)),
        (
            {"bun.lock": ""},
            {"packageManager": "bun@1.2.0"},
            ("bun install --frozen-lockfile",),
        ),
        ({}, {}, ("npm install",)),
    ],
)
def test_node_install_commands_follow_the_lockfile(
    tmp_path: Path,
    files: dict[str, str],
    manifest: dict[str, str],
    command: tuple[str, ...],
) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"dependencies": {"left-pad": "*"}, **manifest})
    )
    for name, content in files.items():
        (tmp_path / name).write_text(content)
    step = steps(tmp_path)["node-dependencies"]
    assert step.commands == command
    assert step.sources[0] == "package.json"


def test_environment_step_lists_names_without_values_or_duplicate_findings(
    tmp_path: Path,
) -> None:
    (tmp_path / "package.json").write_text("{}")
    (tmp_path / ".env.example").write_text(
        "DATABASE_URL=postgres://template-secret\nAPI_KEY=\n1BAD=x\n"
    )
    (tmp_path / ".env").write_text("DATABASE_URL=local-secret\n")
    report = diagnose(tmp_path)
    step = next(step for step in report.onboarding.steps if step.id == "environment")
    assert step.commands == ()
    assert "DATABASE_URL" in step.detail and "API_KEY" in step.detail
    serialized = json.dumps(report.to_dict())
    assert "template-secret" not in serialized and "local-secret" not in serialized
    codes = [finding.code for finding in report.findings]
    assert codes.count("invalid-env-entry") == 1


def test_compose_services_need_manual_confirmation(tmp_path: Path) -> None:
    (tmp_path / "repodoctor.toml").write_text("docker = false\nports = [8000]\n")
    (tmp_path / "compose.yaml").write_text("services:\n  db:\n    image: postgres:16\n")
    guide = steps(tmp_path)
    assert guide["services"].status == "review"
    assert guide["services"].commands == ("docker version", "docker compose up -d")
    assert "db" in guide["services"].detail
    assert guide["ports"].detail == "Stop other programs that use TCP port 8000."


def test_verification_uses_declared_scripts_tests_and_entry_points(
    tmp_path: Path,
) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps(
            {
                "scripts": {
                    "lint": "eslint .",
                    "dev": "next dev",
                    "dev; rm -rf /": "x",
                    "test": "vitest",
                },
            }
        )
    )
    (tmp_path / "pnpm-lock.yaml").write_text("")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\n'
        '[project.scripts]\ndemo = "demo:main"\n'
        '[project.optional-dependencies]\ndev = ["pytest>=8"]\n'
    )
    assert steps(tmp_path)["verify"].commands == (
        "pnpm run dev",
        "pnpm run test",
        "pnpm run lint",
        "demo --help",
        "python -m pytest",
        "repodoctor scan .",
    )


def test_follow_up_steps_cover_security_and_remaining_findings(
    tmp_path: Path,
) -> None:
    (tmp_path / "broken.py").write_text("def broken(:\n")
    (tmp_path / "id_rsa.txt").write_text("-----BEGIN RSA " + "PRIVATE KEY-----\n")
    guide = steps(tmp_path)
    assert guide["security"].status == "action"
    assert guide["remaining-findings"].status == "action"

    markdown = to_markdown(diagnose(tmp_path).onboarding, "demo\x1b[31m")
    assert markdown.startswith("# Set up demo[31m\n")
    assert "Follow-up" not in markdown
    assert "security" not in markdown.lower()


def test_markdown_is_a_shareable_checklist_without_local_results() -> None:
    report = diagnose(DEMO)
    markdown = to_markdown(report.onboarding, DEMO.name)
    assert markdown.startswith("# Set up python-onboarding\n")
    assert "1. [ ] **Install a compatible Python.** Install Python <3.11." in markdown
    assert "   cp .env.example .env" in markdown
    assert "## Verification" in markdown
    for finding in report.findings:
        assert finding.message not in markdown
    assert str(DEMO) not in markdown


def test_cli_prints_terminal_json_and_markdown_guides() -> None:
    runner = CliRunner()
    terminal = runner.invoke(app, ["onboard", str(DEMO)])
    assert terminal.exit_code == 0
    assert "Install a compatible Python" in terminal.output
    assert "cp .env.example .env" in terminal.output

    result = runner.invoke(app, ["onboard", str(DEMO), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert set(payload) == {"root", "findings", "steps"}
    for step in payload["steps"]:
        assert all(i < len(payload["findings"]) for i in step["finding_indexes"])

    markdown = runner.invoke(app, ["onboard", str(DEMO), "--markdown"])
    assert markdown.exit_code == 0
    assert markdown.output == to_markdown(diagnose(DEMO).onboarding, DEMO.name)

    assert (
        runner.invoke(app, ["onboard", str(DEMO), "--json", "--markdown"]).exit_code
        == 2
    )
