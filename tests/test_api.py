import json
import os
import sys
from pathlib import Path

import httpx
import pytest

from repodoctor.api import create_app
from repodoctor.diagnostics import diagnose


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_api_report_and_dashboard_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.delenv("RD_NEEDED", raising=False)
    (project / "pyproject.toml").write_text(
        '[project]\nname = "sample"\nrequires-python = "invalid-specifier"\n'
    )
    (project / ".env.example").write_text("RD_NEEDED=private-example\n")
    (project / "broken.py").write_text("return 42\n")
    assets = tmp_path / "dashboard"
    assets.mkdir()
    (assets / "index.html").write_text("<h1>RepoDoctor</h1>")
    for route in ("dashboard", "docs"):
        (assets / route).mkdir()
        (assets / route / "index.html").write_text(f"<h1>{route}</h1>")

    transport = httpx.ASGITransport(app=create_app(project, assets))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://127.0.0.1:8765"
    ) as client:
        assert (await client.get("/")).text == "<h1>RepoDoctor</h1>"
        dashboard = await client.get("/dashboard/")
        assert dashboard.text == "<h1>dashboard</h1>"
        assert dashboard.headers["content-security-policy"] == "frame-ancestors 'none'"
        assert dashboard.headers["x-frame-options"] == "DENY"
        assert (await client.get("/docs/")).text == "<h1>docs</h1>"
        response = await client.post(
            "/api/scan", headers={"Origin": "http://127.0.0.1:8765"}
        )
        assert (await client.get("/broken.py")).status_code == 404

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    report = response.json()
    assert report == diagnose(project).to_dict()
    assert report["root"] == str(project.resolve())
    assert report["projects"] == ["python"]
    assert {finding["code"] for finding in report["findings"]} == {
        "missing-env",
        "python-syntax",
        "python-version-unverified",
    }
    checks = {item["id"]: item for item in report["checks"]}
    assert {key: check["status"] for key, check in checks.items()} == {
        "metadata": "passed",
        "python-runtime": "warning",
        "environment": "failed",
        "python-source": "failed",
        "security": "passed",
    }
    assert sorted(
        index for check in checks.values() for index in check["finding_indexes"]
    ) == list(range(len(report["findings"])))
    assert "private-example" not in json.dumps(report)


@pytest.mark.anyio
async def test_api_rejects_cross_origin_and_path_selection(tmp_path: Path) -> None:
    transport = httpx.ASGITransport(app=create_app(tmp_path))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://untrusted.example"
    ) as client:
        assert (await client.post("/api/scan")).status_code == 400
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost:8765"
    ) as client:
        assert (
            await client.post("/api/scan", headers={"Origin": "http://other.example"})
        ).status_code == 403
        assert (await client.post("/api/scan?path=../elsewhere")).status_code == 400
        assert (await client.post("/api/scan", json={"path": "/"})).status_code == 400
        assert (await client.get("/api/scan")).status_code == 405
        assert (await client.post("/api/scan")).status_code == 200


@pytest.mark.anyio
async def test_api_reports_unavailable_repository(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    app = create_app(project)
    project.rmdir()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost:8765"
    ) as client:
        response = await client.post("/api/scan")
    assert response.status_code == 404
    assert response.json()["detail"] == "The configured repository is unavailable"


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="Linux non-UTF-8 filenames"
)
@pytest.mark.anyio
async def test_report_serializes_a_non_utf8_filename(tmp_path: Path) -> None:
    source = tmp_path / os.fsdecode(b"sample-\xff.py")
    source.write_text("return 42")
    transport = httpx.ASGITransport(app=create_app(tmp_path))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost:8765"
    ) as client:
        response = await client.post("/api/scan")

    assert response.status_code == 200
    assert response.json() == diagnose(tmp_path).to_dict()
    assert (
        next(
            finding["path"]
            for finding in response.json()["findings"]
            if finding["code"] == "python-syntax"
        )
        == r"sample-\udcff.py"
    )


@pytest.mark.anyio
async def test_repairs_endpoint_only_previews_and_returns_history(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    from repodoctor.repair_plans import prepare_edit
    from repodoctor.repairs import apply

    if os.name != "posix":
        pytest.skip("POSIX file repairs")
    root = tmp_path / "project"
    root.mkdir()
    state = tmp_path / "state"
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    target = root / "repodoctor.toml"
    target.write_text('docker = "false" # PRIVATE-COMMENT\n')
    transport = httpx.ASGITransport(app=create_app(root))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost"
    ) as client:
        assert (
            await client.post(
                "/api/repairs", headers={"Origin": "http://untrusted.example"}
            )
        ).status_code == 403
        assert (
            await client.post("/api/repairs", json={"approved": True})
        ).status_code == 400
        response = await client.post("/api/repairs")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["history"] == []
        proposed = response.json()["actions"][0]
        assert proposed["changes"] == [
            {"line": 1, "before": 'docker = "false"', "after": "docker = false"}
        ]
        assert "PRIVATE-COMMENT" not in response.text
        assert not state.exists()

        edit = prepare_edit(diagnose(root))
        assert edit
        applied, _ = apply(root, edit, approved=True)
        result = (await client.post("/api/repairs")).json()
        assert result["history"][0]["id"] == applied.id
        assert result["history"][0]["status"] == "applied"
        assert result["history"][0]["errors"] == 0
        assert "backup_digest" not in result["history"][0]
        assert "PRIVATE-COMMENT" not in json.dumps(result)


@pytest.mark.anyio
async def test_snapshot_comparison_accepts_only_valid_same_origin_snapshots(
    tmp_path: Path,
) -> None:
    from repodoctor.snapshot_models import Platform, Snapshot
    from repodoctor.snapshots import encode_snapshot

    baseline = encode_snapshot(
        Snapshot(
            Platform("linux", "x86_64"), {}, {}, {}, {}, {"DATABASE_URL": "present"}
        )
    )
    candidate = encode_snapshot(
        Snapshot(
            Platform("darwin", "arm64"), {}, {}, {}, {}, {"DATABASE_URL": "missing"}
        )
    )
    transport = httpx.ASGITransport(app=create_app(tmp_path))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost"
    ) as client:
        route = "/api/snapshots/compare"
        files = {"baseline": baseline, "candidate": candidate}
        assert (
            await client.post(
                route, json=files, headers={"Origin": "https://example.com"}
            )
        ).status_code == 403
        response = await client.post(route, json=files)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.json()[0]["name"] == "DATABASE_URL"
        assert response.json()[0]["relevance"] == "impact"
        bad = await client.post(
            route, json={**files, "candidate": '{"PASSWORD":"private"}'}
        )
        assert bad.status_code == 400
        assert "Candidate" in bad.json()["detail"]
        assert "private" not in bad.text
        assert (
            await client.post(
                route, json={**files, "candidate": "x" * (2 * 1024 * 1024 + 100)}
            )
        ).status_code == 413


@pytest.mark.anyio
async def test_history_api_captures_and_compares_local_checkpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from repodoctor import environment_history
    from repodoctor.snapshot_models import Platform, Snapshot

    root = tmp_path / "checkout"
    root.mkdir()
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    snapshots = iter(
        (
            Snapshot(
                Platform("linux", "x86_64"), {}, {}, {}, {}, {"REQUIRED": "present"}
            ),
            Snapshot(
                Platform("linux", "x86_64"), {}, {}, {}, {}, {"REQUIRED": "missing"}
            ),
        )
    )
    monkeypatch.setattr(environment_history, "capture", lambda _: next(snapshots))
    monkeypatch.setattr(environment_history, "_git_commit", lambda _: "a" * 40)
    transport = httpx.ASGITransport(app=create_app(root))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://localhost"
    ) as client:
        assert (await client.get("/api/history")).json()["entries"] == []
        assert (
            await client.post("/api/history/capture", json={"path": "/"})
        ).status_code == 400
        foreign = {"Origin": "https://example.com"}
        assert (
            await client.post("/api/history/capture", headers=foreign)
        ).status_code == 403
        assert (await client.get("/api/history", headers=foreign)).status_code == 403
        first = await client.post("/api/history/capture")
        second = await client.post("/api/history/capture")
        assert first.status_code == second.status_code == 200
        assert first.json()["id"] == 1 and second.json()["id"] == 2
        response = await client.get("/api/history")
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["entries"][0]["regression"] is True
        assert response.json()["entries"][0]["drift"] == ["Configuration"]
        compared = await client.get(
            "/api/history/compare", params={"baseline": 1, "candidate": 2}
        )
        assert compared.status_code == 200
        assert compared.json()["transition"]["rows"][0]["name"] == "REQUIRED"
        assert compared.json()["regression"] is True
        assert (
            await client.get("/api/history/compare?baseline=1&candidate=999")
        ).status_code == 400
