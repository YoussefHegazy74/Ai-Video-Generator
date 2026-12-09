"""Single-language video generation job routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status

from ...assistant.models import GenerationJobRecord, VideoRecord
from ...assistant.service import AssistantServices
from ..dependencies import get_services
from ..schemas.generation import GenerationJob, GenerationRequest
from ..serializers import generation_job

router = APIRouter(prefix="/api/v1", tags=["generation"])


def _job_response(
    services: AssistantServices, job: GenerationJobRecord
) -> GenerationJob:
    video: VideoRecord | None = None
    if job.video_id:
        video = services.repository.get_video(job.video_id)
    return generation_job(job, video)


@router.post(
    "/documents/{document_id}/generate",
    response_model=GenerationJob,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start exactly one lesson generation in one selected language",
)
def start_generation(
    document_id: str,
    request: GenerationRequest,
    response: Response,
    services: AssistantServices = Depends(get_services),
) -> GenerationJob:
    response.headers["Cache-Control"] = "no-store"
    job = services.generation_service.start_generation(
        document_id=document_id,
        language=request.language,
        audience_level=request.audience_level,
        teaching_style=request.teaching_style,
        custom_guidance=request.custom_guidance,
    )
    return _job_response(services, job)


@router.get(
    "/generation-jobs/{job_id}",
    response_model=GenerationJob,
    summary="Get persisted video-generation status",
)
def get_generation_job(
    job_id: str,
    response: Response,
    services: AssistantServices = Depends(get_services),
) -> GenerationJob:
    response.headers["Cache-Control"] = "no-store"
    job = services.generation_service.get_job(job_id)
    return _job_response(services, job)


@router.get(
    "/documents/{document_id}/generation-jobs",
    response_model=list[GenerationJob],
    summary="List recent generation jobs for one document",
)
def list_generation_jobs(
    document_id: str,
    response: Response,
    limit: int = Query(default=20, ge=1, le=50),
    services: AssistantServices = Depends(get_services),
) -> list[GenerationJob]:
    response.headers["Cache-Control"] = "no-store"
    jobs = services.generation_service.list_jobs(
        document_id=document_id, limit=limit
    )
    return [_job_response(services, job) for job in jobs]


__all__ = ["router"]
