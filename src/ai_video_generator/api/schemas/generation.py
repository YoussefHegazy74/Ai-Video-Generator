"""Pydantic transport schemas for video-generation jobs."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from ...models.lesson_plan import MAX_CUSTOM_GUIDANCE_CHARS
from .assistant import StrictModel, VideoMetadata

GenerationLanguage = Literal["en", "ar"]
GenerationAudienceLevel = Literal["beginner", "intermediate", "advanced"]
GenerationStatus = Literal["queued", "processing", "completed", "failed"]


TeachingStyle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
CustomGuidance = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=MAX_CUSTOM_GUIDANCE_CHARS),
]


class GenerationRequest(StrictModel):
    """One language and optional audience/analogy configuration.

    ``teaching_style`` is retained as the transport/database field name for
    backward compatibility; it now carries the analogy style.
    """

    language: GenerationLanguage
    audience_level: GenerationAudienceLevel = "intermediate"
    teaching_style: TeachingStyle = "none"
    custom_guidance: CustomGuidance = ""


class GenerationJob(BaseModel):
    job_id: str
    document_id: str
    language: GenerationLanguage
    audience_level: GenerationAudienceLevel = "intermediate"
    teaching_style: str = "none"
    custom_guidance: str = ""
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
    "GenerationAudienceLevel",
    "GenerationJob",
    "GenerationLanguage",
    "GenerationRequest",
    "GenerationStatus",
]
