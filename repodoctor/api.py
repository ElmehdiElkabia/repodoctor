"""Local API bound to a repository selected by the operator at startup."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint

from . import environment_history
from .diagnostics import diagnose
from .models import Report
from .project import parse_json, validate_root
from .repair_plans import build_plan, prepare_edit
from .repairs import history
from .snapshot_diff import compare
from .snapshot_models import MAX_SNAPSHOT_BYTES, SnapshotError, parse_snapshot

# The browser sends the two files as JSON strings, including escaped characters.
_MAX_COMPARISON_BODY = 4 * MAX_SNAPSHOT_BYTES + 64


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

    def verify_origin(request: Request, operation: str) -> None:
        origin = request.headers.get("origin")
        expected = f"http://{request.headers.get('host')}"
        if (origin is not None and origin != expected) or request.headers.get(
            "sec-fetch-site"
        ) in {
            "cross-site",
            "same-site",
        }:
            raise HTTPException(403, f"Cross-origin {operation} are disabled")

    @contextmanager
    def local_scan(request: Request, *, operation: str) -> Iterator[None]:
        verify_origin(request, operation)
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
            yield
        finally:
            scan_lock.release()

    @contextmanager
    def scan_report(request: Request) -> Iterator[Report]:
        with local_scan(request, operation="scans"):
            yield diagnose(root)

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

    @app.post("/api/snapshots/compare")
    async def compare_snapshots(request: Request) -> JSONResponse:
        verify_origin(request, "comparisons")
        if (
            request.headers.get("content-type", "").split(";", 1)[0].lower()
            != "application/json"
        ):
            raise HTTPException(415, "Expected a JSON comparison request.")
        if request.query_params:
            raise HTTPException(400, "The comparison accepts no query parameters.")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > _MAX_COMPARISON_BODY:
                raise HTTPException(413, "Comparison request exceeds the size limit.")
            body.extend(chunk)
        try:
            raw = parse_json(body.decode("utf-8"))
        except (ValueError, RecursionError) as error:
            raise HTTPException(400, "Expected valid comparison JSON.") from error
        if (
            not isinstance(raw, dict)
            or raw.keys() != {"baseline", "candidate"}
            or not all(isinstance(value, str) for value in raw.values())
        ):
            raise HTTPException(400, "Expected baseline and candidate snapshot files.")
        snapshots = []
        for side in ("baseline", "candidate"):
            try:
                snapshots.append(parse_snapshot(raw[side]))
            except SnapshotError as error:
                raise HTTPException(
                    400, f"{side.capitalize()} snapshot: {error}"
                ) from error
        return JSONResponse(
            [asdict(row) for row in compare(*snapshots)],
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/history")
    def environment_timeline(
        request: Request,
        before: int | None = Query(None, ge=1, le=environment_history.MAX_ID),
    ) -> JSONResponse:
        verify_origin(request, "history requests")
        try:
            result = environment_history.timeline(root, before=before)
        except (OSError, RuntimeError, SnapshotError, sqlite3.Error) as error:
            raise HTTPException(500, "Environment history is unavailable.") from error
        return JSONResponse(asdict(result), headers={"Cache-Control": "no-store"})

    @app.post("/api/history/capture")
    def record_environment(request: Request) -> JSONResponse:
        with local_scan(request, operation="history captures"):
            try:
                checkpoint = environment_history.capture_checkpoint(root)
            except (OSError, RuntimeError, SnapshotError, sqlite3.Error) as error:
                raise HTTPException(
                    500, "Could not record the environment checkpoint."
                ) from error
        return JSONResponse(asdict(checkpoint), headers={"Cache-Control": "no-store"})

    @app.get("/api/history/compare")
    def compare_history(
        request: Request,
        baseline: int = Query(ge=1, le=environment_history.MAX_ID),
        candidate: int = Query(ge=1, le=environment_history.MAX_ID),
    ) -> JSONResponse:
        verify_origin(request, "history comparisons")
        try:
            result = environment_history.compare_checkpoints(
                root, (baseline, candidate)
            )
        except environment_history.HistoryError as error:
            raise HTTPException(400, str(error)) from error
        except (OSError, RuntimeError, SnapshotError, sqlite3.Error) as error:
            raise HTTPException(500, "Environment history is unavailable.") from error
        return JSONResponse(result.to_dict(), headers={"Cache-Control": "no-store"})

    if assets is not None:
        app.mount("/", StaticFiles(directory=assets, html=True), name="dashboard")
    return app
