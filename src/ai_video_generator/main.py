"""FastAPI application entry point for the Student AI Assistant backend."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.routes import conversations, documents, generation, health
from .assistant.errors import AssistantError
from .assistant.service import AssistantServices
from .core.settings import Settings

LOGGER = logging.getLogger(__name__)


def _cors_origins() -> list[str]:
    raw = os.environ.get(
        "API_CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5173,http://localhost:8501,"
        "http://127.0.0.1:3000,http://127.0.0.1:5173,http://127.0.0.1:8501",
    )
    return [item.strip() for item in raw.split(",") if item.strip()]


def create_app(
    *,
    settings: Settings | None = None,
    services: AssistantServices | None = None,
    bootstrap_legacy: bool = True,
) -> FastAPI:
    """Build the API app, optionally with injected services for tests."""
    settings = settings or Settings.load()
    services = services or AssistantServices.build(
        settings=settings,
        bootstrap_legacy=bootstrap_legacy,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.assistant_services = services
        try:
            # A queued job cannot survive the API process that created it.
            # Processing jobs are kept while their worker heartbeat is fresh.
            services.generation_service.recover_orphaned_jobs()
        except Exception:  # noqa: BLE001 - startup must not be blocked
            LOGGER.exception("Generation job recovery failed")
        try:
            yield
        finally:
            services.close()

    app = FastAPI(
        title="AI Educational Video Generator - Student Assistant",
        version="1.0.0",
        description=(
            "Document-scoped RAG chat for uploaded educational PDF/DOCX files, "
            "with generated-video metadata for the same source document."
        ),
        lifespan=lifespan,
    )
    app.state.assistant_services = services
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Student-Id"],
        expose_headers=["Content-Length", "Content-Range"],
    )

    @app.exception_handler(AssistantError)
    async def assistant_error_handler(
        request: Request, exc: AssistantError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "detail": exc.message},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "code": "validation_error",
                "detail": "The request payload is invalid.",
                "errors": exc.errors(),
            },
        )

    @app.exception_handler(ValueError)
    async def value_error_handler(
        request: Request, exc: ValueError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"code": "invalid_request", "detail": str(exc)},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        LOGGER.exception("Unhandled assistant API error")
        return JSONResponse(
            status_code=500,
            content={
                "code": "internal_error",
                "detail": "An internal error occurred.",
            },
        )

    app.include_router(health.router)
    app.include_router(documents.router)
    app.include_router(conversations.router)
    app.include_router(generation.router)

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "service": "Student AI Assistant",
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    return app


app = create_app()


__all__ = ["app", "create_app"]
