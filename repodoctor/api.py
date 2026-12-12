"""Local API bound to a repository selected by the operator at startup."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from .diagnostics import diagnose
from .models import Report
from .project import validate_root
from .repair_plans import build_plan, prepare_edit
from .repairs import history


def create_app(path: str | Path, assets: Path | None = None) -> FastAPI:
    root = validate_root(path)
    app = FastAPI(title="RepoDoctor", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    scan_lock = Lock()

    @contextmanager
    def scan_report(request: Request, response: Response) -> Iterator[Report]:
        origin = request.headers.get("origin")
        expected = f"http://{request.headers.get('host')}"
        if (origin is not None and origin != expected) or request.headers.get(
            "sec-fetch-site"
        ) in {
            "cross-site",
            "same-site",
        }:
            raise HTTPException(403, "Cross-origin scans are disabled")
        if (
            request.query_params
            or request.headers.get("content-length", "0") != "0"
            or "transfer-encoding" in request.headers
        ):
            raise HTTPException(
                400, "The scan endpoint accepts no parameters or request body"
            )
        if not scan_lock.acquire(blocking=False):
            raise HTTPException(409, "A scan is already running")
        try:
            if validate_root(root) != root:
                raise HTTPException(404, "The configured repository is unavailable")
            report = diagnose(root)
            response.headers["Cache-Control"] = "no-store"
            yield report
        except (OSError, RuntimeError) as error:
            raise HTTPException(
                404, "The configured repository is unavailable"
            ) from error
        finally:
            scan_lock.release()

    @app.post("/api/scan", response_model=Report)
    def scan(request: Request, response: Response) -> Report:
        with scan_report(request, response) as report:
            return report

    @app.post("/api/repairs")
    def repairs(request: Request, response: Response) -> dict[str, Any]:
        with scan_report(request, response) as report:
            actions = build_plan(report, prepare_edit(report))
            try:
                runs = history(root)
            except (OSError, RuntimeError, ValueError, TypeError) as error:
                raise HTTPException(500, "Repair history is unavailable") from error
            return {
                "findings": report.findings,
                "actions": actions,
                "history": [
                    {
                        key: value
                        for key, value in asdict(run).items()
                        if key not in {"backup_digest", "replacement_digest"}
                    }
                    for run in runs
                ],
            }

    if assets is not None:
        app.mount("/", StaticFiles(directory=assets, html=True), name="dashboard")
    return app
