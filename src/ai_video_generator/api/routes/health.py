"""Health and readiness routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ...assistant.service import AssistantServices
from ..dependencies import get_services
from ..schemas.assistant import HealthResponse

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(services: AssistantServices = Depends(get_services)) -> HealthResponse:
    try:
        services.repository.ping()
        database = "ok"
    except Exception:
        database = "unavailable"
    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        database=database,
        version="1.0.0",
    )


@router.get("/ready", response_model=HealthResponse)
def ready(services: AssistantServices = Depends(get_services)) -> HealthResponse:
    return health(services)


__all__ = ["router"]
