"""Local API bound to a repository selected by the operator at startup."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint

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

    @app.middleware("http")
    async def deny_framing(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @contextmanager
    def scan_report(request: Request) -> Iterator[Report]:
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
            try:
                resolved = validate_root(root)
            except (OSError, RuntimeError) as error:
                raise HTTPException(
                    404, "The configured repository is unavailable"
                ) from error
            if resolved != root:
                raise HTTPException(404, "The configured repository is unavailable")
            yield diagnose(root)
        finally:
            scan_lock.release()

    @app.post("/api/scan", response_model=Report)
    def scan(request: Request) -> JSONResponse:
        with scan_report(request) as report:
            return JSONResponse(report.to_dict(), headers={"Cache-Control": "no-store"})

    @app.post("/api/repairs")
    def repairs(request: Request) -> JSONResponse:
        with scan_report(request) as report:
            actions = build_plan(report, prepare_edit(report))
            findings = report.to_dict()["findings"]
            actions = tuple(
                replace(action, path=findings[action.finding_indexes[0]]["path"])
                for action in actions
            )
            try:
                runs = history(root)
            except (OSError, RuntimeError, ValueError, TypeError) as error:
                raise HTTPException(500, "Repair history is unavailable") from error
            payload = {
                "findings": findings,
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
            return JSONResponse(
                jsonable_encoder(payload), headers={"Cache-Control": "no-store"}
            )

    if assets is not None:
        app.mount("/", StaticFiles(directory=assets, html=True), name="dashboard")
    return app
