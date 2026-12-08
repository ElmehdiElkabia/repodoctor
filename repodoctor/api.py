"""Local API bound to a repository selected by the operator at startup."""

from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint

from .diagnostics import diagnose
from .models import Report
from .project import validate_root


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

    @app.post("/api/scan", response_model=Report)
    def scan(request: Request) -> JSONResponse:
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
            report = diagnose(root)
            return JSONResponse(report.to_dict(), headers={"Cache-Control": "no-store"})
        finally:
            scan_lock.release()

    if assets is not None:
        app.mount("/", StaticFiles(directory=assets, html=True), name="dashboard")
    return app
