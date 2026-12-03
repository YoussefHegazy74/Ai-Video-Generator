"""Pydantic transport schemas for video-generation jobs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from .assistant import StrictModel, VideoMetadata

GenerationLanguage = Literal["en", "ar"]
GenerationStatus = Literal["queued", "processing", "completed", "failed"]


class GenerationRequest(StrictModel):
    """Exactly one supported language; extra fields are rejected."""

    language: GenerationLanguage


class GenerationJob(BaseModel):
    job_id: str
    document_id: str
    language: GenerationLanguage
    status: GenerationStatus
    stage: str
    stage_message: str
    error: str | None = None
    video_id: str | None = None
    video: VideoMetadata | None = None
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    updated_at: str


__all__ = [
    "GenerationJob",
    "GenerationLanguage",
    "GenerationRequest",
    "GenerationStatus",
]
