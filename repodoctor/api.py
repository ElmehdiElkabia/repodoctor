"""Local API bound to a repository selected by the operator at startup."""

from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles

from .diagnostics import diagnose
from .models import Report
from .project import validate_root


def create_app(path: str | Path, assets: Path | None = None) -> FastAPI:
    root = validate_root(path)
    app = FastAPI(title="RepoDoctor", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    scan_lock = Lock()

    @app.post("/api/scan", response_model=Report)
    def scan(request: Request, response: Response) -> Report:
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
        except (OSError, RuntimeError) as error:
            raise HTTPException(
                404, "The configured repository is unavailable"
            ) from error
        finally:
            scan_lock.release()
        response.headers["Cache-Control"] = "no-store"
        return report

    if assets is not None:
        app.mount("/", StaticFiles(directory=assets, html=True), name="dashboard")
    return app
