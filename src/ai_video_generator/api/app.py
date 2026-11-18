"""FastAPI application serving the real generation API and studio frontend."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..core.settings import load_settings
from ..services.web_jobs import WebJobError, WebJobManager

_REPO_ROOT = Path(__file__).resolve().parents[3]
_WEB_ROOT = _REPO_ROOT / "web"


class CreateJobRequest(BaseModel):
    upload_id: str = Field(min_length=1, max_length=64)
    pages: str = Field(default="1", min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=500)
    duration: float = Field(default=60, ge=5, le=3600)
    max_scenes: int = Field(default=2, ge=1, le=8)
    language: str = Field(default="en", max_length=32)
    level: str = Field(default="beginner", max_length=32)
    ocr_language: str | None = Field(default=None, max_length=32)


def create_app(
    *,
    settings: Any | None = None,
    manager: WebJobManager | None = None,
    web_root: Path | None = None,
) -> FastAPI:
    active_settings = settings or load_settings()
    active_manager = manager or WebJobManager(
        active_settings,
        max_concurrent_jobs=max(
            1, int(os.environ.get("AIVG_WEB_MAX_CONCURRENT_JOBS", "1"))
        ),
    )
    root = (web_root or _WEB_ROOT).resolve()

    app = FastAPI(title="AI Educational Video Studio", version="1.0")
    app.state.settings = active_settings
    app.state.jobs = active_manager

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        path = request.url.path
        token = os.environ.get("AIVG_WEB_API_TOKEN")
        if token and path.startswith("/api/") and path != "/api/health":
            if request.headers.get("authorization") != f"Bearer {token}":
                return JSONResponse(
                    status_code=401,
                    content={"error": "authentication required"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; media-src 'self'; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'",
        )
        return response

    @app.exception_handler(WebJobError)
    async def web_job_error(_request: Request, exc: WebJobError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": active_manager.public_text(str(exc))},
        )

    @app.exception_handler(ValueError)
    async def value_error(_request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": active_manager.public_text(str(exc))},
        )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "ai-educational-video-studio",
            "demo_available": active_manager.demo_available,
        }

    @app.get("/api/config")
    def config() -> dict[str, Any]:
        return active_manager.config()

    @app.post("/api/uploads")
    async def upload(file: UploadFile = File(...)) -> dict[str, Any]:
        chunks: list[bytes] = []
        size = 0
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > 25 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="PDF exceeds 25 MB")
            chunks.append(chunk)
        return active_manager.save_upload(
            file.filename or "document.pdf", b"".join(chunks)
        )

    @app.get("/api/jobs")
    def list_jobs() -> dict[str, Any]:
        jobs = active_manager.list_jobs()
        return {"jobs": jobs, "count": len(jobs)}

    @app.post("/api/jobs")
    def create_job(payload: CreateJobRequest) -> dict[str, Any]:
        pdf_path = active_manager.upload_path(payload.upload_id)
        return active_manager.create_pdf_job(
            upload_id=payload.upload_id,
            pdf_path=pdf_path,
            page_ranges=payload.pages,
            title=payload.title,
            duration=payload.duration,
            max_scenes=payload.max_scenes,
            language=payload.language,
            level=payload.level,
            ocr_language=payload.ocr_language,
        )

    @app.post("/api/demo-jobs")
    def create_demo_job() -> dict[str, Any]:
        return active_manager.create_demo_job()

    @app.get("/api/jobs/{web_job_id}")
    def get_job(web_job_id: str) -> dict[str, Any]:
        return active_manager.get_job(web_job_id)

    @app.get("/api/jobs/{web_job_id}/quality")
    def get_quality(web_job_id: str) -> dict[str, Any]:
        job = active_manager.get_job(web_job_id)
        quality = job.get("quality")
        if not quality:
            raise HTTPException(status_code=404, detail="quality report is not available")
        return quality

    @app.get("/api/jobs/{web_job_id}/log", response_class=PlainTextResponse)
    def get_log(web_job_id: str) -> str:
        return active_manager.get_log(web_job_id)

    @app.get("/api/jobs/{web_job_id}/figures/{figure_id}")
    def get_figure(web_job_id: str, figure_id: str) -> FileResponse:
        path = active_manager.figure_path(web_job_id, figure_id)
        media_type = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
        }.get(path.suffix.lower(), "application/octet-stream")
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Cache-Control": "private, max-age=300"},
        )

    @app.get("/api/jobs/{web_job_id}/video")
    def get_video(web_job_id: str) -> FileResponse:
        path = active_manager.video_path(web_job_id)
        return FileResponse(
            path,
            media_type="video/mp4",
            filename=f"{web_job_id}.mp4",
            headers={"Cache-Control": "private, max-age=60"},
        )

    @app.post("/api/jobs/{web_job_id}/resume")
    def resume_job(web_job_id: str) -> dict[str, Any]:
        return active_manager.resume_job(web_job_id)

    @app.post("/api/jobs/{web_job_id}/cancel")
    def cancel_job(web_job_id: str) -> dict[str, Any]:
        return active_manager.cancel_job(web_job_id)

    @app.post("/api/jobs/{web_job_id}/rebuild")
    def rebuild_job(web_job_id: str) -> dict[str, Any]:
        return active_manager.rebuild_job(web_job_id)

    if (root / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

    @app.get("/")
    def index() -> FileResponse:
        index_path = root / "index.html"
        if not index_path.is_file():
            raise HTTPException(status_code=500, detail="frontend build is missing")
        return FileResponse(index_path, media_type="text/html")

    @app.get("/favicon.svg")
    def favicon() -> FileResponse:
        path = root / "assets" / "favicon.svg"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="favicon not found")
        return FileResponse(path, media_type="image/svg+xml")

    return app


app = create_app()


def main() -> None:
    import uvicorn

    uvicorn.run(
        "ai_video_generator.api.app:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
    )


if __name__ == "__main__":
    main()
