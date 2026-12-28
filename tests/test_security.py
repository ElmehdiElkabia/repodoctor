import json
import random
import shutil
import string
import subprocess
from hashlib import sha1
from pathlib import Path

import pytest

from repodoctor.checks.security import (
    IndexFormatError,
    find_secrets,
    parse_index,
    sensitive_file,
)
from repodoctor.diagnostics import diagnose
from repodoctor.models import Report
from repodoctor.repair_plans import build_plan

SECURITY_CODES = {
    "exposed-secret",
    "tracked-secret-file",
    "exposed-data-service",
    "git-index-unverified",
    "security-scan-limited",
}
ALNUM = string.ascii_letters + string.digits


def token(prefix: str, length: int, alphabet: str = ALNUM, seed: int = 7) -> str:
    # Assembled at runtime so the repository holds no credential-shaped literals.
    return prefix + "".join(random.Random(seed).choices(alphabet, k=length))


def github_token() -> str:
    return token("gh" + "p_", 36)


def security(report: Report) -> list[tuple[str, str, int | None]]:
    return [
        (finding.code, finding.path, finding.line)
        for finding in report.findings
        if finding.code in SECURITY_CODES
    ]


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def index_entry(path: bytes) -> bytes:
    # A version 2 entry for a regular file with zeroed stat data.
    header = bytes(24) + (0o100644).to_bytes(4, "big") + bytes(12) + bytes(20)
    body = header + min(len(path), 0xFFF).to_bytes(2, "big") + path
    return body + b"\0" * (8 - len(body) % 8)


def index(*paths: bytes) -> bytes:
    data = b"DIRC" + (2).to_bytes(4, "big") + len(paths).to_bytes(4, "big")
    data += b"".join(index_entry(path) for path in paths)
    return data + sha1(data).digest()


@pytest.mark.parametrize(
    "secret,title",
    [
        ("-----BEGIN OPENSSH " + "PRIVATE KEY-----", "private key"),
        (token("AK" + "IA", 16, string.ascii_uppercase + string.digits), "AWS"),
        (github_token(), "GitHub token"),
        (token("github_" + "pat_", 82, ALNUM + "_"), "GitHub token"),
        (token("gl" + "pat-", 20), "GitLab token"),
        (token("xo" + "xb-", 24), "Slack token"),
        (token("sk_" + "live_", 24), "Stripe live key"),
        (token("AI" + "za", 35), "Google API key"),
        (token("np" + "m_", 36), "npm token"),
        (token("pypi-" + "AgEIcHlwaS5vcmc", 60), "PyPI token"),
        (token("sk-ant-" + "api03-", 90), "Anthropic API key"),
        (
            token("sk-proj-", 20) + "T3Blbk" + "FJ" + token("", 20, seed=3),
            "OpenAI API key",
        ),
    ],
)
def test_rules_report_title_and_line_only(secret: str, title: str) -> None:
    matches = list(find_secrets(f"first line\nvalue = '{secret}'\n"))
    assert len(matches) == 1
    assert matches[0][0].startswith(title)
    assert matches[0][1] == 2


def test_placeholders_and_documentation_examples_are_ignored() -> None:
    text = "\n".join(
        [
            "AK" + "IA" + "X" * 16,
            "AK" + "IAIOSFODNN7" + "EXAMPLE",
            "gh" + "p_" + "x" * 36,
            "sk_" + "live_" + "0" * 30,
        ]
    )
    assert list(find_secrets(text)) == []


@pytest.mark.parametrize(
    "path,expected",
    [
        (".env", "local environment file"),
        ("app/.env.production", "local environment file"),
        (".env.example", None),
        ("deploy/id_ed25519", "SSH private key"),
        ("deploy/id_ed25519.pub", None),
        ("home/.aws/credentials", "credential store"),
        (".netrc", "credential store"),
        ("certs/Store.P12", "key store"),
        ("src/environment.py", None),
    ],
)
def test_sensitive_file_names(path: str, expected: str | None) -> None:
    assert sensitive_file(path) == expected


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_git_checkout_reports_tracked_files_without_values(tmp_path: Path) -> None:
    secret = github_token()
    git(tmp_path, "init", "-q")
    (tmp_path / "pyproject.toml").write_text('[project]\nrequires-python = ">=3"\n')
    (tmp_path / "settings.py").write_text(f"TIMEOUT = 3\nTOKEN = '{secret}'\n")
    (tmp_path / ".env").write_text("API_KEY=committed\n")
    (tmp_path / ".env.example").write_text("API_KEY=\n")
    git(tmp_path, "add", "-A")
    # Untracked and ignored files are outside the committed-content scan.
    (tmp_path / "scratch.py").write_text(f"TOKEN = '{secret}'\n")
    (tmp_path / ".env.local").write_text(f"TOKEN={secret}\n")

    report = diagnose(tmp_path)

    assert security(report) == [
        ("tracked-secret-file", ".env", None),
        ("exposed-secret", "settings.py", 2),
    ]
    security_check = next(check for check in report.checks if check.id == "security")
    assert security_check.status == "failed"
    serialized = json.dumps(report.to_dict())
    assert secret not in serialized
    assert "committed" not in serialized
    assert report.has_errors


def test_working_tree_scan_skips_local_dotenv_generated_and_linked_files(
    tmp_path: Path,
) -> None:
    secret = github_token()
    (tmp_path / "app.js").write_text(f"const token = '{secret}';\n")
    (tmp_path / ".env").write_text(f"TOKEN={secret}\n")
    for directory in ("node_modules/pkg", ".cache", "dist"):
        (tmp_path / directory).mkdir(parents=True)
        (tmp_path / directory / "bundle.js").write_text(f"'{secret}'\n")
    (tmp_path / "binary.dat").write_bytes(b"\0" + secret.encode())
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    (outside / "leak.txt").write_text(secret)
    (tmp_path / "linked").symlink_to(outside, target_is_directory=True)
    (tmp_path / "linked.txt").symlink_to(outside / "leak.txt")

    assert security(diagnose(tmp_path)) == [("exposed-secret", "app.js", 1)]


def test_index_paths_cannot_escape_the_repository(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    (root / ".git" / "index").write_bytes(index(b"../outside.txt", b"ok.txt"))
    (tmp_path / "outside.txt").write_text(github_token())
    (root / "ok.txt").write_text(github_token())

    assert security(diagnose(root)) == [("exposed-secret", "ok.txt", 1)]


def test_unreadable_index_falls_back_to_the_working_tree(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "index").write_bytes(b"DIRC" + bytes(40))
    (tmp_path / "config.py").write_text(f"KEY = '{github_token()}'\n")

    assert security(diagnose(tmp_path)) == [
        ("git-index-unverified", ".git", None),
        ("exposed-secret", "config.py", 1),
    ]


def test_git_file_with_a_missing_directory_is_unverified(tmp_path: Path) -> None:
    (tmp_path / ".git").write_text("gitdir: ../missing-worktree\n")
    (tmp_path / "config.py").write_text(f"KEY = '{github_token()}'\n")

    assert security(diagnose(tmp_path)) == [
        ("git-index-unverified", ".git", None),
        ("exposed-secret", "config.py", 1),
    ]


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_linked_worktree_index_is_followed(tmp_path: Path) -> None:
    main = tmp_path / "main"
    main.mkdir()
    git(main, "init", "-q")
    (main / "README.md").write_text("demo\n")
    git(main, "add", "-A")
    git(
        main,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.invalid",
        "commit",
        "-qm",
        "init",
    )
    git(main, "worktree", "add", "-q", str(tmp_path / "linked"))
    linked = tmp_path / "linked"
    (linked / ".env").write_text("A=1\n")
    git(linked, "add", ".env")

    assert security(diagnose(linked)) == [("tracked-secret-file", ".env", None)]


def test_index_parser_rejects_truncated_and_padded_entries() -> None:
    assert parse_index(index(b"a.txt", b"dir/b.txt")) == ["a.txt", "dir/b.txt"]
    valid = index(b"a.txt")
    with pytest.raises(IndexFormatError):
        parse_index(valid[:30])
    corrupted = bytearray(valid[:-20])
    corrupted[-1] = 1
    with pytest.raises(IndexFormatError):
        parse_index(bytes(corrupted) + sha1(corrupted).digest())


def test_settings_exclude_or_disable_the_scan(tmp_path: Path) -> None:
    fixtures = tmp_path / "tests" / "fixtures"
    fixtures.mkdir(parents=True)
    (fixtures / "key.pem").write_text("-----BEGIN RSA " + "PRIVATE KEY-----\n")
    (tmp_path / "repodoctor.toml").write_text(
        'security_exclude = ["tests/fixtures/"]\n'
    )
    report = diagnose(tmp_path)
    assert security(report) == []
    assert any(check.id == "security" for check in report.checks)

    (tmp_path / "repodoctor.toml").write_text("security = false\n")
    assert all(check.id != "security" for check in diagnose(tmp_path).checks)


@pytest.mark.parametrize(
    "config",
    ['security = "no"\n', 'security_exclude = "tests"\n', "security_exclude = [1]\n"],
)
def test_invalid_security_settings_are_errors(tmp_path: Path, config: str) -> None:
    (tmp_path / "repodoctor.toml").write_text(config)
    codes = [finding.code for finding in diagnose(tmp_path).findings]
    assert codes.count("invalid-security-setting") == 1


def test_compose_data_services_published_beyond_loopback(tmp_path: Path) -> None:
    (tmp_path / "repodoctor.toml").write_text("docker = false\n")
    (tmp_path / "compose.yaml").write_text("""
services:
  web:
    image: nginx:alpine
    ports: ["8080:80"]
  db:
    image: postgres:16
    ports: ["5432:5432"]
  local_db:
    image: docker.io/library/mysql:8
    ports: ["127.0.0.1:3306:3306", "[::1]:3307:3306"]
  cache:
    image: redis:7
    ports:
      - target: 6379
        published: "6379"
        host_ip: 0.0.0.0
  queue_cache:
    image: valkey/valkey
    expose: ["6379"]
  configured:
    image: mongo
    ports: ["${BIND:-127.0.0.1}:27017:27017"]
""")
    findings = [
        finding
        for finding in diagnose(tmp_path).findings
        if finding.code == "exposed-data-service"
    ]
    assert [finding.message for finding in findings] == [
        "PostgreSQL service db publishes container port 5432 beyond this machine",
        "Redis service cache publishes container port 6379 beyond this machine",
    ]
    assert all(finding.severity == "warning" for finding in findings)
    assert '"127.0.0.1:5432:5432"' in findings[0].recommendation


def test_security_findings_are_repair_actions_but_not_root_causes(
    tmp_path: Path,
) -> None:
    (tmp_path / "settings.py").write_text(f"TOKEN = '{github_token()}'\n")
    report = diagnose(tmp_path)
    index = next(
        position
        for position, finding in enumerate(report.findings)
        if finding.code == "exposed-secret"
    )
    assert all(
        index not in hypothesis.finding_indexes
        for hypothesis in report.root_causes.hypotheses
    )
    actions = build_plan(report, None)
    assert any(action.finding_indexes == (index,) for action in actions)
