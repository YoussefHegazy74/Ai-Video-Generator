"""FastAPI application serving the real generation API and studio frontend."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..core.settings import load_settings
from ..services.auth import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    AuthError,
    AuthStore,
    LoginRateLimiter,
)
from ..services.web_jobs import WebJobError, WebJobManager, WebJobNotFound

_REPO_ROOT = Path(__file__).resolve().parents[3]
_WEB_ROOT = _REPO_ROOT / "web"


class CreateJobRequest(BaseModel):
    upload_id: str = Field(min_length=1, max_length=64)
    pages: str = Field(default="1", min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=500)
    duration: float | None = Field(default=None, ge=5, le=14400)
    max_scenes: int = Field(default=2, ge=1, le=8)
    language: str = Field(default="en", max_length=32)
    level: str = Field(default="beginner", max_length=32)
    ocr_language: str | None = Field(default=None, max_length=32)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=512)


class FigureDecisionRequest(BaseModel):
    usage: str = Field(min_length=1, max_length=64)
    layout: str = Field(default="auto", max_length=32)
    reviewed: bool = False
    reason: str = Field(default="", max_length=600)
    scene_id: str | None = Field(default=None, max_length=64)
    highlight_box: list[float] | None = Field(default=None, min_length=4, max_length=4)


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _auth_mode(explicit: str | None = None) -> str:
    mode = explicit or os.environ.get("AIVG_WEB_AUTH_MODE")
    if mode:
        return mode
    if os.environ.get("AIVG_WEB_API_TOKEN"):
        return "token"
    return "local"


def create_app(
    *,
    settings: Any | None = None,
    manager: WebJobManager | None = None,
    web_root: Path | None = None,
    auth_mode: str | None = None,
    auth_store: AuthStore | None = None,
) -> FastAPI:
    active_settings = settings or load_settings()
    active_manager = manager or WebJobManager(
        active_settings,
        max_concurrent_jobs=max(
            1, int(os.environ.get("AIVG_WEB_MAX_CONCURRENT_JOBS", "1"))
        ),
    )
    root = (web_root or _WEB_ROOT).resolve()
    explicit_mode = auth_mode or os.environ.get("AIVG_WEB_AUTH_MODE")
    mode = _auth_mode(auth_mode)
    if (
        mode == "local"
        and not explicit_mode
        and os.environ.get("AIVG_WEB_API_TOKEN")
    ):
        mode = "token"
    if mode not in {"local", "accounts", "token", "proxy"}:
        raise ValueError("AIVG_WEB_AUTH_MODE must be local, accounts, token, or proxy")
    registration_enabled = _env_bool("AIVG_WEB_REGISTRATION_ENABLED", False)
    session_hours = float(os.environ.get("AIVG_WEB_SESSION_HOURS", "12"))
    store = auth_store
    if mode == "accounts" and store is None:
        store = AuthStore(
            active_settings.storage_root / "web" / "auth.db",
            session_hours=session_hours,
        )
    limiter = LoginRateLimiter()

    app = FastAPI(title="AI Educational Video Studio", version="1.1")
    app.state.settings = active_settings
    app.state.jobs = active_manager
    app.state.auth_mode = mode
    app.state.auth = store
    app.state.registration_enabled = registration_enabled

    def current_user_id(request: Request) -> str:
        return str(getattr(request.state, "user_id", "local"))

    def cookie_secure(request: Request) -> bool:
        return _env_bool("AIVG_WEB_COOKIE_SECURE", False) or request.url.scheme == "https"

    def harden(response: JSONResponse) -> JSONResponse:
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

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        path = request.url.path
        # Preserve the original deployment-guard behavior: a token supplied at
        # runtime activates bearer auth unless an explicit auth mode was set.
        active_mode = mode
        if (
            active_mode == "local"
            and not explicit_mode
            and os.environ.get("AIVG_WEB_API_TOKEN")
        ):
            active_mode = "token"
        request.state.auth_mode = active_mode
        request.state.user_id = "local"
        request.state.user_email = None
        request.state.csrf_token = None
        if path.startswith("/api/"):
            public_paths = {
                "/api/health",
                "/api/auth/login",
                "/api/auth/register",
                "/api/auth/me",
            }
            if active_mode == "accounts" and path == "/api/config":
                public_paths.add(path)
            if path not in public_paths:
                if active_mode == "token":
                    token = os.environ.get("AIVG_WEB_API_TOKEN")
                    if not token or request.headers.get("authorization") != f"Bearer {token}":
                        return harden(
                            JSONResponse(
                                status_code=401,
                                content={"error": "authentication required"},
                                headers={"WWW-Authenticate": "Bearer"},
                            )
                        )
                    request.state.user_id = "token"
                elif active_mode == "accounts":
                    session = store.get_session(request.cookies.get(SESSION_COOKIE)) if store else None
                    if session is None:
                        return harden(
                            JSONResponse(
                                status_code=401,
                                content={"error": "authentication required"},
                            )
                        )
                    request.state.user_id = session.user.user_id
                    request.state.user_email = session.user.email
                    request.state.csrf_token = session.csrf_token
                    if request.method not in {"GET", "HEAD", "OPTIONS"}:
                        cookie_csrf = request.cookies.get(CSRF_COOKIE)
                        header_csrf = request.headers.get("x-csrf-token")
                        if not cookie_csrf or not header_csrf or cookie_csrf != header_csrf:
                            return harden(
                                JSONResponse(
                                    status_code=403,
                                    content={"error": "CSRF validation failed"},
                                )
                            )
                elif active_mode == "proxy":
                    proxy_user = request.headers.get("x-authenticated-user")
                    if not proxy_user:
                        return harden(
                            JSONResponse(
                                status_code=401,
                                content={"error": "proxy authentication required"},
                            )
                        )
                    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "-", proxy_user).strip("-.")[:64]
                    request.state.user_id = sanitized or "proxy"
                # local mode remains intentionally unauthenticated.
        response = await call_next(request)
        return harden(response)

    @app.exception_handler(WebJobNotFound)
    async def not_found(_request: Request, exc: WebJobNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": "not found"})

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
        payload = active_manager.config()
        payload.update(
            {
                "auth_mode": mode,
                "registration_enabled": registration_enabled and mode == "accounts",
            }
        )
        return payload

    @app.get("/api/auth/me")
    def me(request: Request) -> dict[str, Any]:
        if mode == "accounts":
            session = store.get_session(request.cookies.get(SESSION_COOKIE)) if store else None
            if session is None:
                return {"authenticated": False, "user": None, "csrf_token": None}
            request.state.user_id = session.user.user_id
            return {
                "authenticated": True,
                "user": session.user.to_dict(),
                "csrf_token": session.csrf_token,
            }
        return {
            "authenticated": True,
            "user": {"user_id": current_user_id(request), "email": None},
            "csrf_token": None,
        }

    @app.post("/api/auth/register")
    def register(payload: Credentials, request: Request) -> dict[str, Any]:
        if mode != "accounts" or not registration_enabled or store is None:
            raise HTTPException(status_code=403, detail="registration is disabled")
        key = f"{request.client.host if request.client else 'unknown'}:{payload.email.casefold()}"
        if not limiter.check(key):
            raise HTTPException(status_code=429, detail="too many attempts")
        try:
            user = store.register(payload.email, payload.password)
        except AuthError as exc:
            limiter.fail(key)
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        limiter.reset(key)
        return {"user": user.to_dict()}

    @app.post("/api/auth/login")
    def login(payload: Credentials, request: Request) -> JSONResponse:
        if mode != "accounts" or store is None:
            raise HTTPException(status_code=403, detail="accounts are disabled")
        key = f"{request.client.host if request.client else 'unknown'}:{payload.email.casefold()}"
        if not limiter.check(key):
            raise HTTPException(status_code=429, detail="too many attempts")
        user = store.authenticate(payload.email, payload.password)
        if user is None:
            # Login runs inside a sync endpoint worker; limiter is thread-safe.
            limiter.fail(key)
            raise HTTPException(status_code=401, detail="invalid email or password")
        limiter.reset(key)
        store.delete_session(request.cookies.get(SESSION_COOKIE))
        token, session = store.create_session(user)
        response = JSONResponse(
            {
                "authenticated": True,
                "user": user.to_dict(),
                "csrf_token": session.csrf_token,
            }
        )
        max_age = int(store.session_hours * 3600)
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=max_age,
            httponly=True,
            samesite="lax",
            secure=cookie_secure(request),
            path="/",
        )
        response.set_cookie(
            CSRF_COOKIE,
            session.csrf_token,
            max_age=max_age,
            httponly=False,
            samesite="lax",
            secure=cookie_secure(request),
            path="/",
        )
        return response

    @app.post("/api/auth/logout")
    def logout(request: Request) -> JSONResponse:
        if store is not None:
            store.delete_session(request.cookies.get(SESSION_COOKIE))
        response = JSONResponse({"authenticated": False})
        response.delete_cookie(SESSION_COOKIE, path="/")
        response.delete_cookie(CSRF_COOKIE, path="/")
        return response

    @app.post("/api/uploads")
    async def upload(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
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
            file.filename or "document.pdf",
            b"".join(chunks),
            owner_id=current_user_id(request),
        )

    @app.get("/api/jobs")
    def list_jobs(request: Request) -> dict[str, Any]:
        jobs = active_manager.list_jobs(owner_id=current_user_id(request))
        return {"jobs": jobs, "count": len(jobs)}

    @app.post("/api/jobs")
    def create_job(payload: CreateJobRequest, request: Request) -> dict[str, Any]:
        owner = current_user_id(request)
        pdf_path = active_manager.upload_path(payload.upload_id, owner_id=owner)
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
            owner_id=owner,
        )

    @app.post("/api/demo-jobs")
    def create_demo_job(request: Request) -> dict[str, Any]:
        return active_manager.create_demo_job(owner_id=current_user_id(request))

    @app.get("/api/jobs/{web_job_id}")
    def get_job(web_job_id: str, request: Request) -> dict[str, Any]:
        return active_manager.get_job(web_job_id, owner_id=current_user_id(request))

    @app.get("/api/jobs/{web_job_id}/quality")
    def get_quality(web_job_id: str, request: Request) -> dict[str, Any]:
        job = active_manager.get_job(web_job_id, owner_id=current_user_id(request))
        quality = job.get("quality")
        if not quality:
            raise HTTPException(status_code=404, detail="quality report is not available")
        return quality

    @app.get("/api/jobs/{web_job_id}/log", response_class=PlainTextResponse)
    def get_log(web_job_id: str, request: Request) -> str:
        return active_manager.get_log(
            web_job_id, owner_id=current_user_id(request)
        )

    @app.get("/api/jobs/{web_job_id}/figures/{figure_id}")
    def get_figure(web_job_id: str, figure_id: str, request: Request) -> FileResponse:
        path = active_manager.figure_path(
            web_job_id, figure_id, owner_id=current_user_id(request)
        )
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

    @app.get("/api/jobs/{web_job_id}/figures")
    def list_figures(web_job_id: str, request: Request) -> dict[str, Any]:
        job = active_manager.get_job(
            web_job_id, owner_id=current_user_id(request)
        )
        figures = job.get("figures") or []
        return {"figures": figures, "count": len(figures)}

    @app.post("/api/jobs/{web_job_id}/figures/{figure_id}/decision")
    def update_figure_decision(
        web_job_id: str,
        figure_id: str,
        payload: FigureDecisionRequest,
        request: Request,
    ) -> dict[str, Any]:
        job = active_manager.update_figure_decision(
            web_job_id,
            figure_id,
            usage=payload.usage,
            layout=payload.layout,
            reviewed=payload.reviewed,
            reason=payload.reason,
            scene_id=payload.scene_id,
            highlight_box=payload.highlight_box,
            owner_id=current_user_id(request),
        )
        figures = job.get("figures") or []
        return {"job": job, "figures": figures, "count": len(figures)}

    @app.get("/api/jobs/{web_job_id}/video")
    def get_video(web_job_id: str, request: Request) -> FileResponse:
        path = active_manager.video_path(
            web_job_id, owner_id=current_user_id(request)
        )
        return FileResponse(
            path,
            media_type="video/mp4",
            filename=f"{web_job_id}.mp4",
            headers={"Cache-Control": "private, max-age=60"},
        )

    @app.post("/api/jobs/{web_job_id}/resume")
    def resume_job(web_job_id: str, request: Request) -> dict[str, Any]:
        return active_manager.resume_job(
            web_job_id, owner_id=current_user_id(request)
        )

    @app.post("/api/jobs/{web_job_id}/cancel")
    def cancel_job(web_job_id: str, request: Request) -> dict[str, Any]:
        return active_manager.cancel_job(
            web_job_id, owner_id=current_user_id(request)
        )

    @app.post("/api/jobs/{web_job_id}/rebuild")
    def rebuild_job(web_job_id: str, request: Request) -> dict[str, Any]:
        return active_manager.rebuild_job(
            web_job_id, owner_id=current_user_id(request)
        )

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
